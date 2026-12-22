"""Backtest of pre-match models for BASKETBALL, VOLLEYBALL and HANDBALL on Flashscore results
(tracking/fs_sports/fs_sports.db, built by collect_fs_sports.py). Writes reports/court_sports_calib.json, which
court_sports_picks.py reads (same engine, same fitted numbers).

Only markets SportyBet prices SHORT (1.20-1.45) were tested (checked live on 2026-12-21, see results_court_sports.md):
  basketball: Winner incl. OT (219), 1X2 regular time (1), alternative totals incl. OT (225),
              alternative handicaps incl. OT (223)
  volleyball: Winner (186), total sets (314: Over 3.5 / Under 4.5), 4th set (525), 5th set (526), team to win a
              set (192/193), set handicap (188), 1st set winner (202)
  handball:   1X2 (1), Double Chance (10), 1st half 1X2 (60)   (regular time; SportyBet offers one 50/50 total line)

Settlement (SportyBet help page, read 2026-12-20, saved copy): basketball markets exclude overtime unless the name says
"incl. overtime"; volleyball golden set never counts; handball markets are "at full time" (regular time; a separate
"Winner incl. overtime & penalty" market exists).

Models (only matches BEFORE the game are used; ratings kept per competition):
  basketball / handball: points model. Expected home and away score = league level +- home edge/2 + attack + defence,
    updated after every game (step k tuned on TRAIN only). Residual spread per competition = running average.
    The shape of the error (standardised residual quantiles) is fitted on TRAIN games and used as-is on TEST.
  volleyball: set Elo per competition (logit scale, per-set updates, home edge per competition). Match markets come
    from the set chance with sets treated as independent; then a TRAIN-only calibration map per market.
Time split: TRAIN = earliest 65% of games, TEST = latest 35%. Bands 0.70/0.75/0.80/0.85/0.90+.
Pass rule (project): Tier 1 = lowest band from which EVERY band up wins >= 82% with n >= 200, and TEST from that band
up (pooled, n >= 100) >= 82%. Tier 2 = same with 78%. Competition cap: a competition needs >= 100 legs from the
threshold up winning >= 82% (Tier 1) / 78% (Tier 2); fewer legs -> capped at Tier 2; worse -> excluded.

  python court_sports_backtest.py [--sport basketball|volleyball|handball]
"""
from __future__ import annotations

import argparse
import collections
import json
import math
import sqlite3
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
DB = HERE.parent / "tracking" / "fs_sports" / "fs_sports.db"
OUT = HERE / "reports" / "court_sports_calib.json"
BANDS = ["0.70", "0.75", "0.80", "0.85", "0.90+"]
SPLIT = 0.65
QN = 2001  # stored quantiles of the standardised residuals


def band(p):
    if p >= .90:
        return "0.90+"
    for b in ("0.85", "0.80", "0.75", "0.70"):
        if p >= float(b):
            return b
    return None


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def load(sport, db=DB):
    """finished games, oldest first, de-duplicated (same teams same day), with valid scores"""
    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    rows = c.execute("select event_id, comp, comp_name, season, ts, home, away, home_id, away_id, home_score, away_score,"
                     " home_reg, away_reg, periods, status from matches where sport=? and status in"
                     " ('finished','after_ot','after_pens_or_shootout') order by ts", (sport,)).fetchall()
    seen, out = set(), []
    for eid, comp, cname, season, ts, hn, an, h, a, hs, as_, hr, ar, per, st in rows:
        key = (h, a, ts // 86400)
        if key in seen or hs is None or as_ is None or not h or not a:
            continue
        P = [[_int(x), _int(y)] for x, y in json.loads(per or "[]")]
        if any(v is None for x in P for v in x):
            continue
        g = dict(id=eid, comp=comp, cname=cname, season=season, ts=ts, hn=hn, an=an, h=h, a=a, st=st, P=P)
        if sport == "volleyball":
            sw, sl = sum(x[0] > x[1] for x in P), sum(x[1] > x[0] for x in P)
            if (sw, sl) != (hs, as_) or max(hs, as_) != 3 or len(P) != hs + as_:
                continue          # not a best-of-5 match with full set scores (golden sets etc. excluded)
            g.update(hs=hs, as_=as_)
        else:
            hr = hs if hr is None else hr
            ar = as_ if ar is None else ar
            if sum(x[0] for x in P) not in (hs, hr) and P:
                continue
            g.update(fh=hs, fa=as_, rh=hr, ra=ar)
            if sport == "handball":
                if len(P) < 2:
                    continue
                g.update(h1h=P[0][0], h1a=P[0][1])
            if sport == "basketball" and (hs + as_ < 60 or st == "awarded"):
                continue
        seen.add(key)
        out.append(g)
    return out


# ---------------------------------------------------------------- points model (basketball, handball)
class Points:
    def __init__(self, k, kl=0.01, carry=0.7, sd0=(18.0, 13.0), alpha=0.01, min_team=8, min_comp=50):
        self.k, self.kl, self.carry, self.alpha = k, kl, carry, alpha
        self.sd0, self.min_team, self.min_comp = sd0, min_team, min_comp
        self.C = {}

    def comp(self, c):
        if c not in self.C:
            self.C[c] = dict(L=None, H=0.0, n=0, vT=self.sd0[0] ** 2, vM=self.sd0[1] ** 2, T={})
        return self.C[c]

    def team(self, C, t, season):
        x = C["T"].get(t)
        if x is None:
            x = C["T"][t] = [0.0, 0.0, 0, season, 0]   # attack, defence (conceded above avg), games, season, season games
        if x[3] != season:
            x[0] *= self.carry; x[1] *= self.carry; x[3] = season; x[4] = 0
        return x

    def predict(self, comp, season, h, a):
        C = self.C.get(comp)
        if not C or C["L"] is None or C["n"] < self.min_comp:
            return None
        th, ta = C["T"].get(h), C["T"].get(a)
        if not th or not ta or th[2] < self.min_team or ta[2] < self.min_team:
            return None
        ah = th[:2] if th[3] == season else [th[0] * self.carry, th[1] * self.carry]
        aa = ta[:2] if ta[3] == season else [ta[0] * self.carry, ta[1] * self.carry]
        mh = C["L"] + C["H"] / 2 + ah[0] + aa[1]
        ma = C["L"] - C["H"] / 2 + aa[0] + ah[1]
        return mh, ma, math.sqrt(C["vT"]), math.sqrt(C["vM"])

    def update(self, comp, season, h, a, sh, sa):
        C = self.comp(comp)
        if C["L"] is None:
            C["L"] = (sh + sa) / 2
        th, ta = self.team(C, h, season), self.team(C, a, season)
        mh = C["L"] + C["H"] / 2 + th[0] + ta[1]
        ma = C["L"] - C["H"] / 2 + ta[0] + th[1]
        eh, ea = sh - mh, sa - ma
        k = self.k
        th[0] += k * eh; ta[1] += k * eh; ta[0] += k * ea; th[1] += k * ea
        C["L"] += self.kl * (eh + ea) / 2
        C["H"] += self.kl * (eh - ea)
        if C["n"] >= 10:
            C["vT"] += self.alpha * ((eh + ea) ** 2 - C["vT"])
            C["vM"] += self.alpha * ((eh - ea) ** 2 - C["vM"])
        C["n"] += 1
        for t in (th, ta):
            t[2] += 1; t[4] += 1


class Q:
    """empirical CDF from stored quantiles"""
    def __init__(self, q):
        self.q = np.asarray(q, float)
        self.p = np.linspace(0, 1, len(self.q))

    def F(self, z):
        return float(np.interp(z, self.q, self.p))

    def inv(self, p):
        return float(np.interp(p, self.p, self.q))


def quantiles(z):
    return [round(float(x), 4) for x in np.quantile(np.asarray(z), np.linspace(0, 1, QN))]


# ---------------------------------------------------------------- volleyball set Elo
def sig(x):
    return 1 / (1 + math.exp(-x))


class Sets:
    def __init__(self, k, kh=0.01, carry=0.7, min_team=6, min_comp=40):
        self.k, self.kh, self.carry, self.min_team, self.min_comp = k, kh, carry, min_team, min_comp
        self.C = {}

    def team(self, C, t, season):
        x = C["T"].get(t)
        if x is None:
            x = C["T"][t] = [0.0, 0, season]
        if x[2] != season:
            x[0] *= self.carry; x[2] = season
        return x

    def predict(self, comp, season, h, a):
        C = self.C.get(comp)
        if not C or C["n"] < self.min_comp:
            return None
        th, ta = C["T"].get(h), C["T"].get(a)
        if not th or not ta or th[1] < self.min_team or ta[1] < self.min_team:
            return None
        rh = th[0] if th[2] == season else th[0] * self.carry
        ra = ta[0] if ta[2] == season else ta[0] * self.carry
        return sig(rh - ra + C["H"])

    def update(self, comp, season, h, a, P):
        C = self.C.setdefault(comp, dict(H=0.0, n=0, T={}))
        th, ta = self.team(C, h, season), self.team(C, a, season)
        for x, y in P:
            q = sig(th[0] - ta[0] + C["H"])
            g = (1.0 if x > y else 0.0) - q
            th[0] += self.k * g; ta[0] -= self.k * g; C["H"] += self.kh * g
        C["n"] += 1; th[1] += 1; ta[1] += 1


def vb_raw(q):
    """match markets from a home set chance q, sets independent (best of 5)"""
    r = 1 - q
    p30, p31, p32 = q ** 3, 3 * q ** 3 * r, 6 * q ** 3 * r ** 2
    p03, p13, p23 = r ** 3, 3 * r ** 3 * q, 6 * r ** 3 * q ** 2
    home = p30 + p31 + p32
    return {
        "winner home": home, "winner away": 1 - home,
        "sets over 3.5": 1 - p30 - p03, "sets under 4.5": 1 - p32 - p23,
        "home win a set": 1 - p03, "away win a set": 1 - p30,
        "home -1.5 sets": p30 + p31, "away -1.5 sets": p03 + p13,
        "home +1.5 sets": 1 - p03 - p13, "away +1.5 sets": 1 - p30 - p31,
        "1st set home": q, "1st set away": r,
        "home exactly 1 set No": 1 - p13, "away exactly 1 set No": 1 - p31,
        "home exactly 2 sets No": 1 - p23, "away exactly 2 sets No": 1 - p32,
    }


def vb_won(m, hs, as_, P):
    n = hs + as_
    return {
        "winner home": hs == 3, "winner away": as_ == 3,
        "sets over 3.5": n >= 4, "sets under 4.5": n <= 4,
        "home win a set": hs >= 1, "away win a set": as_ >= 1,
        "home -1.5 sets": hs == 3 and as_ <= 1, "away -1.5 sets": as_ == 3 and hs <= 1,
        "home +1.5 sets": hs >= 2, "away +1.5 sets": as_ >= 2,
        "1st set home": P[0][0] > P[0][1], "1st set away": P[0][1] > P[0][0],
        "home exactly 1 set No": hs != 1, "away exactly 1 set No": as_ != 1,
        "home exactly 2 sets No": hs != 2, "away exactly 2 sets No": as_ != 2,
    }[m]


def _logit(p):
    p = min(max(p, 1e-4), 1 - 1e-4)
    return math.log(p / (1 - p))


def calmap_fit(pairs):
    """TRAIN-only calibration: logit(real) = a + b * logit(raw), fitted by Newton steps (smooth and monotone)"""
    x = np.array([_logit(p) for p, _ in pairs]); y = np.array([1.0 if w else 0.0 for _, w in pairs])
    a, b = 0.0, 1.0
    for _ in range(30):
        p = 1 / (1 + np.exp(-(a + b * x)))
        g = np.array([np.sum(y - p), np.sum((y - p) * x)])
        w = p * (1 - p)
        H = np.array([[np.sum(w), np.sum(w * x)], [np.sum(w * x), np.sum(w * x * x)]])
        d = np.linalg.solve(H, g)
        a, b = a + d[0], b + d[1]
        if abs(d).max() < 1e-7:
            break
    return [round(float(a), 5), round(float(b), 5)]


def calmap_apply(cm, p):
    return sig(cm[0] + cm[1] * _logit(p)) if cm else p


# ---------------------------------------------------------------- per-sport runs
def split_ts(G):
    return sorted(g["ts"] for g in G)[int(len(G) * SPLIT)]


def run_points(sport, G, k, train_end, fit=None):
    """walk forward; returns (rows of predictions with outcome, engine). fit = stored quantiles (else rows only)"""
    sd0 = (18.0, 13.0) if sport == "basketball" else (6.5, 5.5)
    E = Points(k, sd0=sd0)
    rows = []
    for g in G:
        pr = E.predict(g["comp"], g["season"], g["h"], g["a"])
        if pr:
            rows.append((g, pr))
        E.update(g["comp"], g["season"], g["h"], g["a"], g["rh"], g["ra"])
    return rows, E


def tune_points(sport, G, train_end):
    best = None
    for k in (0.02, 0.035, 0.05, 0.075, 0.1, 0.15):
        rows, _ = run_points(sport, G, k, train_end)
        tr = [(g, p) for g, p in rows if g["ts"] < train_end]
        mse = sum(((g["rh"] + g["ra"]) - (p[0] + p[1])) ** 2 + ((g["rh"] - g["ra"]) - (p[0] - p[1])) ** 2 for g, p in tr) / len(tr)
        print(f"   k={k}: TRAIN mse(total)+mse(margin) {mse:.1f} on {len(tr)} games")
        if not best or mse < best[0]:
            best = (mse, k)
    return best[1]


def tune_sets(G, train_end):
    best = None
    for k in (0.04, 0.07, 0.1, 0.15, 0.2):
        E, ll, n = Sets(k), 0.0, 0
        for g in G:
            q = E.predict(g["comp"], g["season"], g["h"], g["a"])
            if q is not None and g["ts"] < train_end:
                for x, y in g["P"]:
                    ll -= math.log(q if x > y else 1 - q); n += 1
            E.update(g["comp"], g["season"], g["h"], g["a"], g["P"])
        print(f"   k={k}: TRAIN set log-loss {ll / n:.4f} on {n} sets")
        if not best or ll / n < best[0]:
            best = (ll / n, k)
    return best[1]


class Rec:
    """collects (market, comp, test?, p, won) and summarises by band"""
    def __init__(self):
        self.r = collections.defaultdict(list)

    def add(self, market, comp, test, p, won):
        if p >= 0.70 and won is not None:
            self.r[market].append((comp, test, p, bool(won)))

    def summary(self):
        out = {}
        for m, L in self.r.items():
            C = {b: [0, 0] for b in BANDS}; T = {b: [0, 0] for b in BANDS}; Ctr = {b: [0, 0] for b in BANDS}
            sp = {b: 0.0 for b in BANDS}
            for comp, test, p, w in L:
                b = band(p)
                C[b][0] += w; C[b][1] += 1; sp[b] += p
                (T if test else Ctr)[b][0] += w; (T if test else Ctr)[b][1] += 1
            out[m] = dict(all=C, test=T, train=Ctr, avg_model={b: round(sp[b] / C[b][1], 4) for b in BANDS if C[b][1]})
        return out


def threshold(C, T, bar):
    for i, b in enumerate(BANDS):
        up = BANDS[i:]
        if all(C[x][1] >= 200 and C[x][0] / C[x][1] >= bar for x in up):
            tw, tn = sum(T[x][0] for x in up), sum(T[x][1] for x in up)
            return (b, tw, tn) if tn >= 100 and tw / tn >= bar else None
    return None


def verdict(rec):
    S = rec.summary()
    res = {}
    for m, s in S.items():
        t1, t2 = threshold(s["all"], s["test"], .82), threshold(s["all"], s["test"], .78)
        comps = {}
        for bar_name, t in (("t1", t1), ("t2", t2)):
            if not t:
                continue
            i = BANDS.index(t[0])
            agg = collections.defaultdict(lambda: [0, 0])
            for comp, test, p, w in rec.r[m]:
                if BANDS.index(band(p)) >= i:
                    agg[comp][0] += w; agg[comp][1] += 1
            comps[bar_name] = {c: v for c, v in agg.items()}
        res[m] = dict(s, tier1_from=t1[0] if t1 else None, tier1_test=[t1[1], t1[2]] if t1 else None,
                      tier2_from=t2[0] if t2 else None, tier2_test=[t2[1], t2[2]] if t2 else None, comps=comps)
    return res


def bt_points(sport, G, train_end):
    k = tune_points(sport, G, train_end)
    rows, E = run_points(sport, G, k, train_end)
    tr = [(g, p) for g, p in rows if g["ts"] < train_end]
    z = collections.defaultdict(list)
    for g, (mh, ma, sT, sM) in tr:
        z["tot_reg"].append((g["rh"] + g["ra"] - mh - ma) / sT)
        z["mar_reg"].append((g["rh"] - g["ra"] - mh + ma) / sM)
        z["tot_fin"].append((g["fh"] + g["fa"] - mh - ma) / sT)
        z["mar_fin"].append((g["fh"] - g["fa"] - mh + ma) / sM)
    fit = {key: quantiles(v) for key, v in z.items()}
    QQ = {key: Q(v) for key, v in fit.items()}
    h1 = None
    if sport == "handball":   # separate 1st-half points model
        G1 = [dict(g, rh=g["h1h"], ra=g["h1a"]) for g in G]
        k1 = tune_points(sport, G1, train_end)
        rows1, E1 = run_points(sport, G1, k1, train_end)
        z1 = [(g["rh"] - g["ra"] - p[0] + p[1]) / p[3] for g, p in rows1 if g["ts"] < train_end]
        h1 = dict(k=k1, mar=quantiles(z1))
        Q1 = Q(h1["mar"])
        R1 = {g["id"]: p for g, p in rows1}
    rec = Rec()
    for g, (mh, ma, sT, sM) in rows:
        test = g["ts"] >= train_end
        c = g["comp"]
        pm, pt = mh - ma, mh + ma
        for key, val in markets_points(sport, QQ, pm, pt, sT, sM).items():
            rec_points(rec, sport, key, val, g, c, test)
        if sport == "handball" and g["id"] in R1:
            p1 = R1[g["id"]]
            for key, val in markets_h1(Q1, p1[0] - p1[1], p1[3]).items():
                d1 = g["h1h"] - g["h1a"]
                won = {"1H home": d1 > 0, "1H away": d1 < 0, "1H draw": d1 == 0}[key]
                rec.add(key, c, test, val, won)
    out = dict(k=k, fit=fit, n_games=len(G), n_rated=len(rows), h1=h1, verdict=verdict(rec))
    return out


def markets_h1(Q1, pm, sM):
    a, b = Q1.F((0.5 - pm) / sM), Q1.F((-0.5 - pm) / sM)
    return {"1H home": 1 - a, "1H away": b, "1H draw": a - b}


def markets_points(sport, QQ, pm, pt, sT, sM):
    """fixed-line markets: {name: p}; alternative lines are handled in rec_points / line_p"""
    out = {}
    Mr = QQ["mar_reg"]
    a, b = Mr.F((0.5 - pm) / sM), Mr.F((-0.5 - pm) / sM)
    if sport == "basketball":
        Mf = QQ["mar_fin"]
        hf = 1 - Mf.F((0 - pm) / sM)
        out.update({"winner incl OT home": hf, "winner incl OT away": 1 - hf,
                    "1X2 reg home": 1 - a, "1X2 reg away": b,
                    "_alt": None})
    else:
        out.update({"1X2 home": 1 - a, "1X2 away": b, "1X2 draw": a - b,
                    "DC 1X": 1 - b, "DC X2": a, "DC 12": 1 - (a - b)})
    return out


def line_p(QQ, key, pred, sd, line):
    """P(value > line) for value = total or home margin (incl OT: _fin)"""
    return 1 - QQ[key].F((line - pred) / sd)


def half(x):
    return math.floor(x) + 0.5


def rec_points(rec, sport, key, val, g, c, test):
    if key == "_alt":
        return
    if sport == "basketball":
        dr, df = g["rh"] - g["ra"], g["fh"] - g["fa"]
        won = {"winner incl OT home": df > 0, "winner incl OT away": df < 0,
               "1X2 reg home": dr > 0, "1X2 reg away": dr < 0}[key]
    else:
        d = g["rh"] - g["ra"]
        won = {"1X2 home": d > 0, "1X2 away": d < 0, "1X2 draw": d == 0, "DC 1X": d >= 0, "DC X2": d <= 0,
               "DC 12": d != 0}[key]
    rec.add(key, c, test, val, won)


def bt_basketball_alt(G, res, train_end):
    """alternative totals and handicaps incl. OT: for every game and every band target, the .5 line whose chance is
    nearest the band middle (one leg per game per band per side)"""
    k = res["k"]
    QQ = {key: Q(v) for key, v in res["fit"].items()}
    rows, _ = run_points("basketball", G, k, train_end)
    rec = Rec()
    targets = (0.725, 0.775, 0.825, 0.875, 0.925)
    for g, (mh, ma, sT, sM) in rows:
        test = g["ts"] >= train_end
        tot, mar = g["fh"] + g["fa"], g["fh"] - g["fa"]
        pt, pm = mh + ma, mh - ma
        used = set()
        for tg in targets:
            # Over: P(tot > L) = tg -> L = pt + sT * inv(1 - tg)
            for side in ("over", "under"):
                zq = QQ["tot_fin"].inv(1 - tg if side == "over" else tg)
                L = half(pt + sT * zq)
                p = line_p(QQ, "tot_fin", pt, sT, L)
                p = p if side == "over" else 1 - p
                if (side, L) in used:
                    continue
                used.add((side, L))
                rec.add(f"total incl OT {side}", g["comp"], test, p, tot > L if side == "over" else tot < L)
            for side in ("home", "away"):
                zq = QQ["mar_fin"].inv(1 - tg if side == "home" else tg)
                L = half(pm + sM * zq)          # home covers if margin > L  (home handicap = -L)
                p = line_p(QQ, "mar_fin", pm, sM, L)
                p = p if side == "home" else 1 - p
                if (side, L) in used:
                    continue
                used.add((side, L))
                backed_line = -L if side == "home" else L     # handicap of the backed team
                kind = "plus" if backed_line > 0 else "minus"
                won = mar > L if side == "home" else mar < L
                rec.add(f"handicap incl OT {kind}", g["comp"], test, p, won)
    return verdict(rec)


def bt_volleyball(G, train_end):
    k = tune_sets(G, train_end)
    E = Sets(k)
    pairs = collections.defaultdict(list)
    rows = []
    for g in G:
        q = E.predict(g["comp"], g["season"], g["h"], g["a"])
        if q is not None:
            rows.append((g, q))
        E.update(g["comp"], g["season"], g["h"], g["a"], g["P"])
    for g, q in rows:
        if g["ts"] < train_end:
            for m, p in vb_raw(q).items():
                pairs[m].append((p, vb_won(m, g["hs"], g["as_"], g["P"])))
    cal = {m: calmap_fit(v) for m, v in pairs.items()}
    rec, rec_raw = Rec(), Rec()
    for g, q in rows:
        test = g["ts"] >= train_end
        for m, p in vb_raw(q).items():
            won = vb_won(m, g["hs"], g["as_"], g["P"])
            rec_raw.add(m, g["comp"], test, p, won)
            rec.add(m, g["comp"], test, calmap_apply(cal[m], p), won)
    return dict(k=k, cal=cal, n_games=len(G), n_rated=len(rows), verdict=verdict(rec),
                verdict_raw={m: {kk: v[kk] for kk in ("all", "test", "tier1_from", "tier2_from")}
                             for m, v in verdict(rec_raw).items()})


def show(sport, V):
    for m, v in sorted(V.items()):
        if m.startswith("_"):
            continue
        cells = " ".join(f"{b}:{v['all'][b][0] / v['all'][b][1]:.3f}/{v['all'][b][1]}" if v['all'][b][1] else f"{b}:-"
                         for b in BANDS)
        tcells = " ".join(f"{v['test'][b][0] / v['test'][b][1]:.3f}" if v['test'][b][1] else "-" for b in BANDS)
        print(f"  {sport[:4]} {m:26} T1 {v['tier1_from']} T2 {v['tier2_from']} | {cells} | TEST {tcells}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sport", default="all")
    a = ap.parse_args()
    out = json.loads(OUT.read_text()) if OUT.exists() else {}
    for sport in ("basketball", "volleyball", "handball"):
        if a.sport not in ("all", sport):
            continue
        G = load(sport)
        te = split_ts(G)
        print(f"{sport}: {len(G)} games, TEST from {__import__('datetime').datetime.utcfromtimestamp(te):%Y-%m-%d}")
        if sport == "volleyball":
            res = bt_volleyball(G, te)
        else:
            res = bt_points(sport, G, te)
            if sport == "basketball":
                res["verdict"].update(bt_basketball_alt(G, res, te))
        res["train_end"] = te
        show(sport, res["verdict"])
        out[sport] = res
        OUT.write_text(json.dumps(out))
    print("->", OUT)


if __name__ == "__main__":
    main()
