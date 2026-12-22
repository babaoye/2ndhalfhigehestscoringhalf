"""Backtest: ICE HOCKEY (all Flashscore leagues incl. AHL, ECHL, DEL2, Swiss League, Slovakia, VHL, MHL ...),
BASEBALL (Mexico LMP, Venezuela LVBP, Dominican LIDOM, Australia ABL) and RUGBY UNION (Top 14, URC, Premiership ...)
on the Flashscore history in tracking/fs_sports/fs_sports.db (collect_fs_sports.py).

Settlement (SportyBet rules, read 2026-12-21 from the saved sportybet.com/ng/help?nav=sports page):
  * Hockey: every market is REGULAR TIME unless its name says otherwise; "if a game is decided by a penalty
    shootout, one goal is added to the winning team's score and the game total ... applies to all markets, which
    includes overtime". Because that sentence can be read as also changing regular-time markets, a regular-time
    leg here WINS ONLY IF IT WINS BOTH WAYS (on the 60-minute score, and on that score +1 for the shootout winner).
    "incl. overtime and penalties" markets (412 total, 410 handicap, 406 winner) = final score (OT goal or +1 SO).
    Period markets: that period only.
  * Baseball: SportyBet offers only 251 Winner, 258 Total and 256 Handicap, all "incl. extra innings" -> final score.
  * Rugby: Over/Under = regular time; handicap "extra time is taken into consideration" -> final score;
    1st-half markets = 1st half.
Data checks: hockey regular time = sum of the 3 periods (75,077 games, 31 inconsistent rows dropped; 20.4% level
after 60 min, as on OddsPortal); OT/SO games must be level after 60 and decided by 1 goal.

Model (prior matches only): each team's last 10 games IN THE SAME COMPETITION (>= 6 needed), league mean of the
last 400 team-games. mu_home = b . [1, home for, away against, league mean, GD diff] (and mirrored for away), least
squares on TRAIN. Hockey: Poisson per team, independent (+ per-league share of level games going to a shootout,
from TRAIN). Rugby / baseball: normal, sd of team / total / margin residuals per league (TRAIN; pooled if small).
TRAIN = earliest 65% of each sport's games, TEST = latest 35% (the regression and sds never see TEST).
Every possible leg with model chance 0.70-0.95 is scored (a live leg can't exceed 0.95: price >= 1.20 and model at
most 15 points above SportyBet). Bands 0.70, 0.75, 0.80, 0.85, 0.90 (=0.90-0.95); n = distinct games.

  python hockeyplus_backtest.py [--sport ice-hockey|baseball|rugby]  -> reports/hockeyplus_calib.json
"""
from __future__ import annotations

import argparse, collections, json, math, sqlite3, statistics as S, time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
DB = HERE.parent / "tracking" / "fs_sports" / "fs_sports.db"
OUT = HERE / "reports" / "hockeyplus_calib.json"
BANDS = ["0.70", "0.75", "0.80", "0.85", "0.90"]
NWIN, NMIN, LGMAX = 10, 6, 400
G = 13  # hockey goal grid 0..12


def band(p):
    if p < 0.70 or p > 0.95:
        return None
    return BANDS[min(4, int((p - 0.70) / 0.05 + 1e-9))]


def Phi(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


# ----------------------------------------------------------------------------------------------------- data
def load(sport):
    con = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True)
    q = ("select event_id, comp, ts, home, away, coalesce(home_id, home), coalesce(away_id, away), home_score, "
         "away_score, periods, status from matches where sport=? and ab='3' and status in "
         "('finished','after_ot','after_pens_or_shootout') order by ts")
    out, bad = [], 0
    for eid, comp, ts, hn, an, hid, aid, hs, as_, per, st in con.execute(q, (sport,)):
        try:
            P = [(int(x[0]), int(x[1])) if str(x[0]).isdigit() and str(x[1]).isdigit() else None for x in json.loads(per or "[]")]
        except Exception:
            P = []
        g = dict(id=eid, comp=comp, ts=ts, hn=hn, an=an, h=hid, a=aid, final=(hs, as_), so=st == "after_pens_or_shootout",
                 ot=st != "finished")
        if hs is None or as_ is None:
            bad += 1; continue
        if sport == "ice-hockey":
            if len(P) < 3 or None in P[:3]:
                bad += 1; continue
            rt = (sum(p[0] for p in P[:3]), sum(p[1] for p in P[:3]))
            if (not g["ot"] and rt != (hs, as_)) or (g["ot"] and (rt[0] != rt[1] or abs(hs - as_) != 1 or hs + as_ != rt[0] + rt[1] + 1)):
                bad += 1; continue
            g["st"] = {"rt": rt, "p1": P[0]}
        elif sport == "rugby":
            if len(P) < 2 or None in P[:2]:
                bad += 1; continue
            rt = (P[0][0] + P[1][0], P[0][1] + P[1][1])
            if not g["ot"] and rt != (hs, as_):
                bad += 1; continue
            g["st"] = {"rt": rt, "h1": P[0]}
        else:
            g["st"] = {"rt": (hs, as_)}
        out.append(g)
    return out, bad


PERS = {"ice-hockey": ("rt", "p1"), "rugby": ("rt", "h1"), "baseball": ("rt",)}


class State:
    """team / league histories, updated game by game (prior games only)"""
    def __init__(self, sport):
        self.sport = sport
        self.hist = collections.defaultdict(lambda: collections.deque(maxlen=NWIN))
        self.lg = collections.defaultdict(lambda: collections.deque(maxlen=LGMAX))
        self.name = {}

    def feats(self, comp, h, a):
        H, A = self.hist[(comp, h)], self.hist[(comp, a)]
        if len(H) < NMIN or len(A) < NMIN:
            return None
        gd = S.mean(x["rt"][0] - x["rt"][1] for x in H) - S.mean(x["rt"][0] - x["rt"][1] for x in A)
        out = {}
        for per in PERS[self.sport]:
            L = self.lg[(comp, per)]
            if len(L) < 40:
                return None
            m = lambda D, i: S.mean(x[per][i] for x in D)
            lm = S.mean(L)
            out[per] = ([1, m(H, 0), m(A, 1), lm, gd], [1, m(A, 0), m(H, 1), lm, -gd])
        return out

    def add(self, g):
        c = g["comp"]
        self.hist[(c, g["h"])].append({k: v for k, v in g["st"].items()})
        self.hist[(c, g["a"])].append({k: (v[1], v[0]) for k, v in g["st"].items()})
        for per in PERS[self.sport]:
            self.lg[(c, per)].extend(g["st"][per])
        self.name[g["h"]], self.name[g["a"]] = g["hn"], g["an"]


# -------------------------------------------------------------------------------------------------- markets
def hockey_markets():
    """(group, key, settle, win(h, a)) ; key = what SportyBet calls it (market id, outcome, line).
    settle: 'reg' 60-min score (+ both-ways shootout rule), 'ot' final incl OT/SO, 'p1' 1st period, 'pure' 60-min only."""
    M = []
    for L in (3.5, 4.5, 5.5, 6.5, 7.5):
        M += [("match total Over", f"18|Over|{L}", "reg", lambda h, a, L=L: h + a > L),
              ("match total Under", f"18|Under|{L}", "reg", lambda h, a, L=L: h + a < L),
              ("match total Over (60 min only)", f"pure|Over|{L}", "pure", lambda h, a, L=L: h + a > L),
              ("match total Under (60 min only)", f"pure|Under|{L}", "pure", lambda h, a, L=L: h + a < L),
              ("total incl OT Over", f"412|Over|{L}", "ot", lambda h, a, L=L: h + a > L),
              ("total incl OT Under", f"412|Under|{L}", "ot", lambda h, a, L=L: h + a < L)]
    for L in (0.5, 1.5, 2.5, 3.5, 4.5):
        M += [("team total Over", f"19|Over|{L}", "reg", lambda h, a, L=L: h > L),
              ("team total Under", f"19|Under|{L}", "reg", lambda h, a, L=L: h < L),
              ("team total Over", f"20|Over|{L}", "reg", lambda h, a, L=L: a > L),
              ("team total Under", f"20|Under|{L}", "reg", lambda h, a, L=L: a < L),
              ("team total Over (60 min only)", f"pure19|Over|{L}", "pure", lambda h, a, L=L: h > L),
              ("team total Under (60 min only)", f"pure19|Under|{L}", "pure", lambda h, a, L=L: h < L),
              ("team total Over (60 min only)", f"pure20|Over|{L}", "pure", lambda h, a, L=L: a > L),
              ("team total Under (60 min only)", f"pure20|Under|{L}", "pure", lambda h, a, L=L: a < L)]
    for x in (0.5, 1.5, 2.5):  # x = handicap given to the side
        for sgn in (1, -1):
            hx = sgn * x
            grp = "+" if sgn > 0 else "-"
            M += [(f"AH regular time {grp}", f"16|Home|{hx}", "reg", lambda h, a, hx=hx: h + hx > a),
                  (f"AH regular time {grp}", f"16|Away|{hx}", "reg", lambda h, a, hx=hx: a + hx > h)]
            if x > 0.5:
                M += [(f"handicap incl OT {grp}", f"410|Home|{hx}", "ot", lambda h, a, hx=hx: h + hx > a),
                      (f"handicap incl OT {grp}", f"410|Away|{hx}", "ot", lambda h, a, hx=hx: a + hx > h)]
    M += [("double chance 1X", "10|1X", "reg", lambda h, a: h >= a), ("double chance X2", "10|X2", "reg", lambda h, a: a >= h),
          ("double chance 12", "10|12", "reg", lambda h, a: h != a),
          ("1X2 win (60 min)", "1|Home", "reg", lambda h, a: h > a), ("1X2 win (60 min)", "1|Away", "reg", lambda h, a: a > h),
          ("winner incl OT", "406|Home", "ot", lambda h, a: h > a), ("winner incl OT", "406|Away", "ot", lambda h, a: a > h),
          ("GG Yes", "29|Yes", "reg", lambda h, a: h > 0 and a > 0), ("GG No", "29|No", "reg", lambda h, a: h == 0 or a == 0)]
    for L in (0.5, 1.5, 2.5):
        M += [("1st period total Over", f"446|Over|{L}", "p1", lambda h, a, L=L: h + a > L),
              ("1st period total Under", f"446|Under|{L}", "p1", lambda h, a, L=L: h + a < L)]
    return M


HM = hockey_markets()


def hockey_weights():
    """per market: weight vectors over the 13x13 grid: A (no SO), Bh/Ba (tie -> +1 home/away)"""
    ii, jj = np.meshgrid(range(G), range(G), indexing="ij")
    tie = (ii == jj).ravel()
    W = {}
    for grp, key, st, w in HM:
        A = np.array([w(i, j) for i, j in zip(ii.ravel(), jj.ravel())], float)
        Bh = np.array([w(i + 1, j) for i, j in zip(ii.ravel(), jj.ravel())], float)
        Ba = np.array([w(i, j + 1) for i, j in zip(ii.ravel(), jj.ravel())], float)
        if st in ("reg",):
            W[key] = (A * ~tie, A * tie, A * Bh * tie, A * Ba * tie)
        elif st == "ot":
            W[key] = (A * ~tie, 0 * A, Bh * tie, Ba * tie)
        else:  # pure / p1
            W[key] = (A, 0 * A, 0 * A, 0 * A)
    return W


HW = hockey_weights()


def pois(mu):
    mu = max(mu, 0.05)
    v = np.array([math.exp(-mu) * mu ** k / math.factorial(k) for k in range(G)])
    v[-1] += max(0.0, 1 - v.sum())
    return v


HKEYS = [k for _, k, _, _ in HM]
HST = np.array([s for _, _, s, _ in HM])
_W = [np.stack([HW[k][i] for k in HKEYS], 1) for i in range(4)]  # 4 x (169, K)


def hockey_probs(mu, mu1, q, eta):
    """mu = (home, away) 60-min goals, mu1 = 1st period; q = P(level game goes to a shootout), eta = P(home wins OT/SO)"""
    M = np.outer(pois(mu[0]), pois(mu[1])).ravel()
    M1 = np.outer(pois(mu1[0]), pois(mu1[1])).ravel()
    A, At, Bh, Ba = (M @ w for w in _W)
    A1 = M1 @ _W[0]
    P = np.where(HST == "reg", A + (1 - q) * At + q * eta * Bh + q * (1 - eta) * Ba,
                 np.where(HST == "ot", A + eta * Bh + (1 - eta) * Ba, np.where(HST == "p1", A1, A)))
    return dict(zip(HKEYS, P.tolist()))


def hockey_actual(g):
    rt, fin, p1 = g["st"]["rt"], g["final"], g["st"]["p1"]
    out = {}
    for grp, key, st, w in HM:
        if st == "reg":
            out[key] = w(*rt) and (not g["so"] or w(*fin))
        elif st == "ot":
            out[key] = w(*fin)
        elif st == "p1":
            out[key] = w(*p1)
        else:
            out[key] = w(*rt)
    return out


def normal_markets(sport, mu, mu1, sd, fine=False):
    """rugby / baseball: {key: (group, p)}; lines on a grid around the model; sd = dict of residual sds"""
    out = {}
    pers = [("rt", mu, "")] + ([("h1", mu1, "1H ")] if sport == "rugby" and mu1 else [])
    for per, (mh, ma), tag in pers:
        sT, sM, sH, sA = sd[per]["tot"], sd[per]["mar"], sd[per]["home"], sd[per]["away"]
        tot, mar = mh + ma, mh - ma
        step = 2 if sport == "rugby" and not fine else 1
        mid = {"tot": tot, "home": mh, "away": ma}
        mk = {"rugby": {("rt", "tot"): "18", ("rt", "home"): "19", ("rt", "away"): "20", ("h1", "tot"): "68", ("h1", "home"): "69", ("h1", "away"): "70"},
              "baseball": {("rt", "tot"): "258", ("rt", "home"): "bh", ("rt", "away"): "ba"}}[sport]
        for who, s in (("tot", sT), ("home", sH), ("away", sA)):
            base = math.floor(mid[who])
            for k in range(-40, 41, step):
                L = base + k + 0.5
                if L < 0:
                    continue
                po = 1 - Phi((L - mid[who]) / s)
                grpn = f"{tag}{'match' if who == 'tot' else 'team'} total"
                out[f"{mk[(per, who)]}|Over|{L}"] = (f"{grpn} Over", po)
                out[f"{mk[(per, who)]}|Under|{L}"] = (f"{grpn} Under", 1 - po)
        ahk = {"rt": "16" if sport == "rugby" else "256", "h1": "66"}[per]
        rng = range(-45, 46, 1 if fine else 2) if sport == "rugby" else (-2.5, -1.5, 1.5, 2.5)
        for x in rng:
            hx = x + 0.5 if sport == "rugby" else x
            if hx == int(hx):
                continue
            ph = 1 - Phi((-hx - mar) / sM)  # P(margin + hx > 0)
            out[f"{ahk}|Home|{hx}"] = (f"{tag}AH {'+' if hx > 0 else '-'}", ph)
            out[f"{ahk}|Away|{-hx}"] = (f"{tag}AH {'+' if -hx > 0 else '-'}", 1 - ph)
        if per == "rt":
            pd_ = Phi((0.5 - mar) / sM) - Phi((-0.5 - mar) / sM)
            ph = 1 - Phi((0.5 - mar) / sM)
            pa = 1 - ph - pd_
            if sport == "rugby":
                out.update({"10|1X": ("double chance (home or draw / away or draw)", ph + pd_),
                            "10|X2": ("double chance (home or draw / away or draw)", pa + pd_),
                            "1|Home": ("1X2 win", ph), "1|Away": ("1X2 win", pa)})
            else:
                out.update({"251|Home": ("winner", ph / (ph + pa)), "251|Away": ("winner", pa / (ph + pa))})
    return out


def normal_actual(sport, key, g):
    mid, side, *L = key.split("|")
    rt, fin = g["st"]["rt"], g["final"]
    h1 = g["st"].get("h1")
    L = float(L[0]) if L else None
    if mid in ("18", "258"):
        v = sum(rt)
    elif mid in ("19", "bh"):
        v = rt[0]
    elif mid in ("20", "ba"):
        v = rt[1]
    elif mid == "68":
        v = sum(h1)
    elif mid == "69":
        v = h1[0]
    elif mid == "70":
        v = h1[1]
    elif mid in ("16", "256", "66"):
        sc = h1 if mid == "66" else fin
        return sc[0] + L > sc[1] if side == "Home" else sc[1] + L > sc[0]
    elif mid == "10":
        return fin[0] >= fin[1] if side == "1X" else fin[1] >= fin[0]
    elif mid in ("1", "251"):
        return fin[0] > fin[1] if side == "Home" else fin[1] > fin[0]
    return v > L if side == "Over" else v < L


# ---------------------------------------------------------------------------------------------- fit + run
def build_rows(sport, games):
    st = State(sport)
    rows = []
    for g in games:
        f = st.feats(g["comp"], g["h"], g["a"])
        if f:
            rows.append((g, f))
        st.add(g)
    return rows, st


def fit(sport, rows, cut):
    """least squares on TRAIN -> model dict; also residual sds per league (normal sports) / shootout shares (hockey)"""
    tr = [(g, f) for g, f in rows if g["ts"] < cut]
    model = {"cut": cut}
    for per in PERS[sport]:
        for side, j in (("home", 0), ("away", 1)):
            X = np.array([f[per][j] for g, f in tr], float)
            y = np.array([g["st"][per][j] for g, f in tr], float)
            b, *_ = np.linalg.lstsq(X, y, rcond=None)
            model[f"{per}/{side}"] = [float(x) for x in b]
    res = collections.defaultdict(lambda: collections.defaultdict(list))
    for g, f in tr:
        for per in PERS[sport]:
            mh, ma = mus(model, f, per)
            ah, aa = g["st"][per]
            for comp in (g["comp"], "*"):
                R = res[(comp, per)]
                R["home"].append(ah - mh); R["away"].append(aa - ma)
                R["tot"].append(ah + aa - mh - ma); R["mar"].append(ah - aa - (mh - ma))
        if sport == "ice-hockey" and g["st"]["rt"][0] == g["st"]["rt"][1]:
            for comp in (g["comp"], "*"):
                R = res[(comp, "ties")]
                R["so"].append(g["so"]); R["homewin"].append(g["final"][0] > g["final"][1])
    sds, ties = {}, {}
    for (comp, per), R in res.items():
        if per == "ties":
            if len(R["so"]) >= 60:
                ties[comp] = [S.mean(R["so"]), S.mean(R["homewin"]), len(R["so"])]
        elif len(R["tot"]) >= 150:
            sds.setdefault(comp, {})[per] = {k: float(np.std(v)) for k, v in R.items()}
    model["sd"], model["ties"] = sds, ties
    return model


def mus(model, f, per):
    return (max(0.05, float(np.dot(model[f"{per}/home"], f[per][0]))), max(0.05, float(np.dot(model[f"{per}/away"], f[per][1]))))


def probs(sport, model, comp, f, fine=False):
    """{key: (group, p)} for one game"""
    if sport == "ice-hockey":
        q, eta, _ = model["ties"].get(comp) or model["ties"]["*"]
        P = hockey_probs(mus(model, f, "rt"), mus(model, f, "p1"), q, eta)
        grp = {k: gname for gname, k, s, w in HM}
        return {k: (grp[k], p) for k, p in P.items()}
    sd = {per: (model["sd"].get(comp) or {}).get(per) or model["sd"]["*"][per] for per in PERS[sport]}
    return normal_markets(sport, mus(model, f, "rt"), mus(model, f, "h1") if sport == "rugby" else None, sd, fine)


def run(sport):
    t0 = time.time()
    games, bad = load(sport)
    rows, _ = build_rows(sport, games)
    ts = sorted(g["ts"] for g, f in rows)
    cut = ts[int(len(ts) * 0.65)]
    model = fit(sport, rows, cut)
    acc = {}  # (scope, comp, group, band) -> [wins, legs, set(games)]
    def put(scope, comp, grp, b, won, gid):
        r = acc.setdefault((scope, comp, grp, b), [0, 0, set()])
        r[0] += won; r[1] += 1; r[2].add(gid)
    for g, f in rows:
        P = probs(sport, model, g["comp"], f)
        act = hockey_actual(g) if sport == "ice-hockey" else None
        part = "TEST" if g["ts"] >= cut else "train"
        for key, (grp, p) in P.items():
            b = band(p)
            if not b:
                continue
            won = act[key] if act is not None else normal_actual(sport, key, g)
            for scope in ("all", part):
                put(scope, "*", grp, b, won, g["id"])
                put(scope, g["comp"], grp, b, won, g["id"])
    calib = {}
    for (scope, comp, grp, b), (w, n, gs) in acc.items():
        calib.setdefault(comp, {}).setdefault(grp, {}).setdefault(scope, {})[b] = [w, n, len(gs)]
    print(f"{sport}: {len(games)} games ({bad} dropped), {len(rows)} with history; TEST from "
          f"{time.strftime('%Y-%m-%d', time.gmtime(cut))}; {time.time() - t0:.0f}s")
    return {"games": len(games), "dropped": bad, "scored": len(rows), "test_from": time.strftime('%Y-%m-%d', time.gmtime(cut)),
            "model": model, "calib": calib}


def valid_bands(A):
    """bands with >= 200 games (a band with fewer games is NOT validated: no leg is ever taken from it)"""
    return [b for b in BANDS if A.get(b, [0, 0, 0])[2] >= 200]


def verdict(C):
    """pass rule: lowest band from which EVERY validated band up (>= 200 games each, no gaps) wins >= 82% (Tier 1) /
    78% (Tier 2), and the TEST legs of those bands pooled (>= 100 games) win >= the same rate.
    Bands above the last band with >= 200 games are not validated (legs there are refused by the picker).
    -> {tier: {"from": band, "to": band, "all": [w, n, games], "TEST": [w, n, games]}}"""
    out = {}
    A, T = C.get("all", {}), C.get("TEST", {})
    ok = valid_bands(A)
    for tier, bar in ((1, .82), (2, .78)):
        for i, b in enumerate(BANDS):
            if b not in ok:
                continue
            j = i
            while j + 1 < len(BANDS) and BANDS[j + 1] in ok:
                j += 1
            up = BANDS[i:j + 1]
            if all(A[x][0] / A[x][1] >= bar for x in up):
                tw, tn, tg = (sum(T.get(x, [0, 0, 0])[k] for x in up) for k in range(3))
                aw, an, ag = (sum(A.get(x, [0, 0, 0])[k] for x in up) for k in range(3))
                if tg >= 100 and tw / tn >= bar:
                    out[tier] = {"from": b, "to": up[-1], "all": [aw, an, ag], "TEST": [tw, tn, tg]}
                break
    return out


def report(sp, R):
    print(f"\n{sp}: {R['games']} games, {R['scored']} scored, TEST from {R['test_from']}")
    print(f"{'group':42} " + " ".join(f"{b:>15}" for b in BANDS) + "   verdict (TEST of the passing bands)")
    for grp in sorted(R["calib"]["*"]):
        C = R["calib"]["*"][grp]
        cells = []
        for b in BANDS:
            w, n, g = C.get("all", {}).get(b, [0, 0, 0])
            cells.append(f"{w / n:6.1%} g{g:>6}" if n else " " * 15)
        v = R["verdict"][grp]
        k = 1 if 1 in v or "1" in v else 2 if 2 in v or "2" in v else None
        if k:
            x = v.get(k) or v.get(str(k))
            vs = f"T{k} {x['from']}-{x['to']} TEST {x['TEST'][0] / x['TEST'][1]:.1%} ({x['TEST'][2]} g)"
        else:
            vs = "fail"
        print(f"{grp:42} " + " ".join(cells) + "   " + vs)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sport", choices=["ice-hockey", "baseball", "rugby"], action="append")
    ap.add_argument("--verdict-only", action="store_true", help="recompute verdicts from the saved calib, no backtest")
    a = ap.parse_args()
    res = json.loads(OUT.read_text()) if OUT.exists() else {}
    for sp in a.sport or ["ice-hockey", "baseball", "rugby"]:
        R = res[sp] if a.verdict_only else run(sp)
        R["verdict"] = {grp: verdict(C) for grp, C in R["calib"]["*"].items()}
        res[sp] = R
        report(sp, R)
    OUT.write_text(json.dumps(res, default=list))
    print("->", OUT)


if __name__ == "__main__":
    main()
