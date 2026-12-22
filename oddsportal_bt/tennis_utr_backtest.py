"""Tennis backtest on Sportradar results (= SportyBet's settlement feed): UTR Pro Tennis Tour men/women, WTA, WTA 125K.

Data: tracking/tdata/sr_tennis.db (collect_sr_tennis.py), 14 Dec 2025 -> now, singles only ("/" in a name = doubles).

Model (pre-match, built ONLY from matches before the one being scored, in time order):
  - Point model: every player has a serve rating S and a return rating R (logit scale), updated online after each
    match from Sportradar "Service Points Won" (stat 141, "won/lost/total"). Chance A wins a point on serve vs B =
    sigmoid(mu_tour + S_A - R_B). From the two serve-point chances an exact game / tie-break / set / best-of-3 model
    gives every market (winner, 1st set, correct score, to win a set, total sets, total games, player games,
    1st set games).
  - Elo on match results (K = 250 / (matches + 5) ** 0.4), one pool for men (UTR Men) and one for women (UTR Women +
    WTA + WTA 125K share players).
  - A match is scored only if both players have >= 5 earlier results and >= 3 earlier matches with serve stats.
  - Per market and tour group a logistic (Platt) layer is fitted on TRAIN only: [logit(point model), logit(Elo)]
    for winner-type markets, [logit(point model)] for games markets.
Split: TRAIN = earliest 65% of scored matches (by start time), TEST = latest 35%.

Settlement (SportyBet tennis rules, read from sportybet.com/ng/help?nav=sports, saved 2026-12-20):
  - "In case of default, retirement or walkover of any player, all undecided bets are considered void."
    -> walkover / canceled: void. Retired: a leg already decided before the retirement stands (1st set winner when set 1
    was completed, "to win a set" Yes when that player already won a set, Over lines already passed, total sets Over
    2.5 once a 3rd set started); everything else void.
  - "If a match tie-break is played as a deciding set in Best of 3 format, it will be considered as the 3rd set.
    Every tie-break or Match tie-break counts as 1 game." -> a 3rd set stored as e.g. 10-8 counts 1-0 in games.
Bands of model chance: 0.70, 0.75, 0.80, 0.85, 0.90+. One leg per match, market side and band (multi-line markets keep
the lowest-chance line in that band, so correlated lines of one match are not counted twice).
PASS RULE (project): Tier 1 = from a threshold band upward EVERY band wins >= 82% with n >= 200 (a top band with < 200
is pooled into the band below), and TEST of those bands pooled has n >= 100 and wins >= 82%. Tier 2 = same at 78%.

  python tennis_utr_backtest.py            -> reports/tennis_utr_calib.json + printed tables
"""
import collections, json, math, sqlite3, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
DB = HERE.parent / "tracking" / "tdata" / "sr_tennis.db"
CALIB = HERE / "reports" / "tennis_utr_calib.json"
POOL = {"UTR Men": "M", "UTR Women": "W", "WTA": "W", "WTA 125K": "W"}
GROUP = {"UTR Men": "UTR Men", "UTR Women": "UTR Women", "WTA": "WTA", "WTA 125K": "WTA"}  # WTA 125K pooled with WTA
BANDS = ["0.70", "0.75", "0.80", "0.85", "0.90+"]
MIN_RES, MIN_STATS = 5, 3
# lines SportyBet offers (census + live check): total games, player games, 1st set games
TOT_LINES = [x + .5 for x in range(16, 28)]
PL_LINES = [x + .5 for x in range(7, 16)]
S1_LINES = [7.5, 8.5, 9.5, 10.5, 11.5, 12.5]


def sig(x):
    return 1 / (1 + math.exp(-x))


def logit(p):
    p = min(max(p, 1e-6), 1 - 1e-6)
    return math.log(p / (1 - p))


def band(p):
    return "0.90+" if p >= .90 else f"{math.floor(p * 20) / 20:.2f}"


# ---------------------------------------------------------------- exact point -> match model
def hold(p):
    q = 1 - p
    return p ** 4 * (1 + 4 * q + 10 * q * q) + 20 * p ** 3 * q ** 3 * p * p / (1 - 2 * p * q)


def tiebreak(pa, pb, first=7):
    """P(A wins a tie-break to `first`, A serves the first point). pa/pb = serve-point win chances."""
    from functools import lru_cache

    @lru_cache(None)
    def f(i, j):
        if i >= first and i - j >= 2:
            return 1.0
        if j >= first and j - i >= 2:
            return 0.0
        if i >= first - 1 and j >= first - 1 and i == j:
            w, l = pa * (1 - pb), (1 - pa) * pb
            return w / (w + l)
        k = i + j
        a_serves = k == 0 or ((k - 1) // 2) % 2 == 1
        pw = pa if a_serves else 1 - pb
        return pw * f(i + 1, j) + (1 - pw) * f(i, j + 1)
    return f(0, 0)


def set_dist(pa, pb):
    """final set scores {(gA, gB): prob}, averaged over who serves first (tie-break counted as one game)."""
    ha, hb = hold(pa), hold(pb)
    out = collections.defaultdict(float)
    for a_first in (True, False):
        P = {(0, 0): 0.5}
        for k in range(12):
            nxt = collections.defaultdict(float)
            for (i, j), pr in P.items():
                if i + j != k:
                    continue
                a_srv = (k % 2 == 0) == a_first
                pw = ha if a_srv else 1 - hb
                for (ni, nj), q in (((i + 1, j), pw), ((i, j + 1), 1 - pw)):
                    if (ni == 6 and nj <= 4) or (nj == 6 and ni <= 4) or (ni == 7 and nj == 5) or (nj == 7 and ni == 5):
                        out[(ni, nj)] += pr * q
                    else:
                        nxt[(ni, nj)] += pr * q
            P = {**{s: v for s, v in P.items() if sum(s) != k}, **nxt}
        pr = P.get((6, 6), 0)
        if pr:
            # game 13 (tie-break): first server is whoever served game 1 of the set
            t = tiebreak(pa, pb) if a_first else 1 - tiebreak(pb, pa)
            out[(7, 6)] += pr * t
            out[(6, 7)] += pr * (1 - t)
    return dict(out)


def conv(*ds):
    r = {(0, 0): 1.0}
    for d in ds:
        n = collections.defaultdict(float)
        for (a, b), p in r.items():
            for (c, e), q in d.items():
                n[(a + c, b + e)] += p * q
        r = n
    return r


def markets(pa, pb):
    """every market chance for player A (home) vs B from serve-point chances."""
    S = set_dist(pa, pb)
    SA = {k: v for k, v in S.items() if k[0] > k[1]}
    SB = {k: v for k, v in S.items() if k[0] < k[1]}
    sa = sum(SA.values())
    p20a, p20b = sa * sa, (1 - sa) ** 2
    games = collections.defaultdict(float)
    for d, w in ((conv(SA, SA), 1), (conv(SB, SB), 1), (conv(SA, SB, SA), 2), (conv(SA, SB, SB), 2)):
        for k, v in d.items():
            games[k] += v * w
    tot, ga, gb = collections.defaultdict(float), collections.defaultdict(float), collections.defaultdict(float)
    for (a, b), v in games.items():
        tot[a + b] += v; ga[a] += v; gb[b] += v
    s1 = collections.defaultdict(float)
    for (a, b), v in S.items():
        s1[a + b] += v
    return {"win": p20a + 2 * sa * (1 - sa) * sa, "set1": sa, "cs20": p20a, "cs02": p20b, "aset": 1 - p20b,
            "bset": 1 - p20a, "three": 1 - p20a - p20b, "tot": dict(tot), "ga": dict(ga), "gb": dict(gb), "s1": dict(s1)}


def p_over(dist, line):
    return sum(v for k, v in dist.items() if k > line)


def mean(dist):
    return sum(k * v for k, v in dist.items())


# ---------------------------------------------------------------- ratings (prior matches only)
class Ratings:
    def __init__(self):
        self.S, self.R = collections.defaultdict(float), collections.defaultdict(float)
        self.nS = collections.Counter()
        self.elo = collections.defaultdict(lambda: 1500.0)
        self.nE = collections.Counter()
        self.mu = {"UTR Men": logit(.60), "UTR Women": logit(.55), "WTA": logit(.56), "WTA 125K": logit(.55)}
        self.last = {}

    def ready(self, a, b):
        return min(self.nE[a], self.nE[b]) >= MIN_RES and min(self.nS[a], self.nS[b]) >= MIN_STATS

    def point(self, cat, a, b):
        mu = self.mu[cat]
        return sig(mu + self.S[a] - self.R[b]), sig(mu + self.S[b] - self.R[a])

    def p_elo(self, a, b):
        return 1 / (1 + 10 ** ((self.elo[b] - self.elo[a]) / 400))

    def update(self, cat, a, b, winner, stats, ts):
        """winner 'home'/'away' (finished matches only); stats (wonA, totA, wonB, totB) serve points or None"""
        if winner in ("home", "away"):
            e = self.p_elo(a, b)
            ka, kb = 250 / (self.nE[a] + 5) ** .4, 250 / (self.nE[b] + 5) ** .4
            r = 1.0 if winner == "home" else 0.0
            self.elo[a] += ka * (r - e); self.elo[b] -= kb * (r - e)
            self.nE[a] += 1; self.nE[b] += 1
        if stats and stats[1] >= 10 and stats[3] >= 10:
            mu = self.mu[cat]
            for srv, ret, w, t in ((a, b, stats[0], stats[1]), (b, a, stats[2], stats[3])):
                e = sig(mu + self.S[srv] - self.R[ret])
                obs = (w + e * 8) / (t + 8)
                d = logit(obs) - logit(e)
                ls, lr = max(.07, 1 / (self.nS[srv] + 2)), max(.07, 1 / (self.nS[ret] + 2))
                self.S[srv] += .6 * ls * d
                self.R[ret] -= .6 * lr * d
                self.mu[cat] += .004 * d
            self.nS[a] += 1; self.nS[b] += 1
        self.last[a] = self.last[b] = ts


def serve_stats(c):
    out = {}
    for mid, h, a in c.execute("select match_id, home, away from stats where stat_id='141'"):
        try:
            wh, _, th = (int(x) for x in h.split("/")); wa, _, ta = (int(x) for x in a.split("/"))
            out[mid] = (wh, th, wa, ta)
        except Exception:
            pass
    return out


def load(db=DB):
    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    rows = []
    for mid, cat, tour, ts, raw_h, home, raw_a, away, winner, per, status, hu, au in c.execute(
            "select match_id, cat, tournament, ts, home_id, home, away_id, away, winner, periods, status, "
            "json_extract(raw,'$.teams.home.uid'), json_extract(raw,'$.teams.away.uid') from matches order by ts, match_id"):
        if "/" in (home or "") + (away or "") or cat not in POOL:
            continue
        rows.append(dict(mid=mid, cat=cat, tour=tour, ts=ts, a=f"{POOL[cat]}{hu}", b=f"{POOL[cat]}{au}", home=home,
                         away=away, winner=winner, per=json.loads(per) if per else None, status=status))
    return rows, serve_stats(c)


# ---------------------------------------------------------------- settlement
def set_games(per, k):
    s = per.get(f"p{k}")
    if not s:
        return None
    h, a = s["home"], s["away"]
    if k == 3 and max(h, a) >= 8:           # deciding match tie-break -> one game (SportyBet rule)
        return (1, 0) if h > a else (0, 1)
    return h, a


def set_done(h, a):
    return (max(h, a) == 6 and abs(h - a) >= 2) or max(h, a) == 7


def settle(m, kind, side, line=None):
    """1 win / 0 loss / None void. kind: win set1 cs20 cs02 aset bset three tot ga gb s1; side 'A','B','Over','Under'."""
    st, per = m["status"], m["per"] or {}
    if st not in ("finished", "retired") or not per.get("p1"):
        return None
    fin = st == "finished"
    sets = [set_games(per, k) for k in (1, 2, 3)]
    sets = [s for s in sets if s]
    done = [s for s in sets if set_done(*s) or (fin and s is sets[-1])]
    if kind == "win":
        if not fin or m["winner"] not in ("home", "away"):
            return None
        return int((m["winner"] == "home") == (side == "A"))
    if kind == "set1":
        h, a = sets[0]
        if not (set_done(h, a) or fin):
            return None
        return int((h > a) == (side == "A"))
    if kind in ("cs20", "cs02"):
        if not fin:
            return None
        want = "home" if kind == "cs20" else "away"
        r = int(len(sets) == 2 and m["winner"] == want)
        return r if side == "Yes" else 1 - r
    if kind in ("aset", "bset"):
        wonA = sum(1 for s in done if s[0] > s[1]); wonB = sum(1 for s in done if s[1] > s[0])
        won = wonA if kind == "aset" else wonB
        if won:
            return 1 if side == "Yes" else 0
        return (0 if side == "Yes" else 1) if fin else None
    if kind == "three":
        if len(sets) >= 3:
            return int(side == "Over")
        return int(side == "Under") if fin else None
    if kind in ("tot", "ga", "gb", "s1"):
        if kind == "s1":
            h, a = sets[0]; g = h + a; complete = set_done(h, a) or fin
        else:
            g = sum(s[0] + s[1] if kind == "tot" else s[0] if kind == "ga" else s[1] for s in sets); complete = fin
        if g > line:
            return int(side == "Over")
        return int(side == "Under") if complete else None
    raise ValueError(kind)


# ---------------------------------------------------------------- legs per match
WIN_KINDS = {"win": ("A", "B"), "set1": ("A", "B"), "cs20": ("Yes",), "cs02": ("Yes",), "aset": ("Yes",),
             "bset": ("Yes",), "three": ("Over", "Under")}
NAMES = {"win": "winner", "set1": "1st set winner", "cs20": "correct score 2:0", "cs02": "correct score 2:0",
         "aset": "to win a set", "bset": "to win a set", "three": "total sets", "tot": "total games",
         "ga": "player games", "gb": "player games", "s1": "1st set games"}


def raw_legs(mk, pe):
    """(kind, side, line, raw point-model chance of the leg, elo chance of the leg or None)"""
    out = []
    out += [("win", "A", None, mk["win"], pe), ("win", "B", None, 1 - mk["win"], 1 - pe),
            ("set1", "A", None, mk["set1"], pe), ("set1", "B", None, 1 - mk["set1"], 1 - pe),
            ("cs20", "Yes", None, mk["cs20"], pe), ("cs02", "Yes", None, mk["cs02"], 1 - pe),
            ("aset", "Yes", None, mk["aset"], pe), ("bset", "Yes", None, mk["bset"], 1 - pe),
            ("three", "Over", None, mk["three"], None), ("three", "Under", None, 1 - mk["three"], None)]
    for kind, lines in (("tot", TOT_LINES), ("ga", PL_LINES), ("gb", PL_LINES), ("s1", S1_LINES)):
        mu = mean(mk[kind])
        for L in lines:
            if kind != "s1" and abs(L - mu) > 4:
                continue
            po = p_over(mk[kind], L)
            out += [(kind, "Over", L, po, None), (kind, "Under", L, 1 - po, None)]
    return out


def mkey(kind, side):
    """market family used for calibration and pass/fail (home/away sides pooled as 'favourite-agnostic')."""
    if kind in ("win", "set1"):
        return NAMES[kind]
    if kind in ("cs20", "cs02"):
        return "correct score 2:0"
    if kind in ("aset", "bset"):
        return "to win a set"
    return f"{NAMES[kind]} {side}"


def feats(raw, pe):
    return [logit(raw)] + ([logit(pe)] if pe is not None else [])


def fit_logit(X, y, l2=1e-3, it=50):
    X = np.column_stack([np.ones(len(X)), np.array(X)]); y = np.array(y, float)
    w = np.zeros(X.shape[1]); w[1] = 1.0
    for _ in range(it):
        p = 1 / (1 + np.exp(-X @ w))
        g = X.T @ (p - y) + l2 * w
        H = (X * (p * (1 - p))[:, None]).T @ X + l2 * np.eye(len(w))
        step = np.linalg.solve(H, g)
        w -= step
        if np.abs(step).max() < 1e-8:
            break
    return [float(v) for v in w]


def apply(w, f):
    return sig(w[0] + sum(a * b for a, b in zip(w[1:], f)))


def threshold(C, T, need=.82):
    """lowest band from which every band up wins >= need with n >= 200 (top band < 200 pooled into the one below),
    and TEST of those bands pooled n >= 100 and >= need. Returns (band, all_w, all_n, test_w, test_n) or None."""
    bands = [b for b in BANDS if C.get(b, [0, 0])[1] > 0]
    # pool small top bands downward
    cells = []
    for b in bands:
        w, n = C[b]; tw, tn = T.get(b, [0, 0])
        cells.append([b, w, n, tw, tn])
    while len(cells) >= 2 and cells[-1][2] < 200:
        last = cells.pop()
        for i in (1, 2, 3, 4):
            cells[-1][i] += last[i]
    for i in range(len(cells)):
        up = cells[i:]
        if up and all(c[2] >= 200 and c[1] / c[2] >= need for c in up):
            tw, tn = sum(c[3] for c in up), sum(c[4] for c in up)
            if tn >= 100 and tw / tn >= need:
                return cells[i][0], sum(c[1] for c in up), sum(c[2] for c in up), tw, tn
    return None


def run():
    rows, ss = load()
    R = Ratings()
    scored = []
    for m in rows:
        a, b, cat = m["a"], m["b"], m["cat"]
        if m["status"] in ("finished", "retired") and m["per"] and R.ready(a, b):
            pa, pb = R.point(cat, a, b)
            scored.append((m, pa, pb, R.p_elo(a, b)))
        if m["status"] == "finished":
            R.update(cat, a, b, m["winner"], ss.get(m["mid"]), m["ts"])
        elif m["status"] == "retired":
            R.update(cat, a, b, None, None, m["ts"])
    print(f"{len(rows)} singles rows, {len(scored)} scored matches (both players with history)")
    cut = scored[int(len(scored) * .65)][0]["ts"]
    print("TEST from", __import__("datetime").datetime.utcfromtimestamp(cut).date())
    cache = {}
    legs = []   # (group, market key, kind, side, line, raw, pe, result, is_test, mid)
    for m, pa, pb, pe in scored:
        key = (round(pa, 3), round(pb, 3))
        mk = cache.get(key) or cache.setdefault(key, markets(pa, pb))
        for kind, side, line, raw, pel in raw_legs(mk, pe):
            res = settle(m, kind, side, line)
            if res is None:
                continue
            legs.append((GROUP[m["cat"]], mkey(kind, side), kind, side, line, raw, pel, res, m["ts"] >= cut, m["mid"]))
    print(f"{len(legs)} settled candidate legs")
    # Platt layer per group x market, TRAIN only
    platt = {}
    by = collections.defaultdict(list)
    for L in legs:
        by[(L[0], L[1])].append(L)
    for (g, mkk), LL in by.items():
        tr = [L for L in LL if not L[8]]
        if len(tr) < 300:
            continue
        platt[f"{g}|{mkk}"] = fit_logit([feats(L[5], L[6]) for L in tr], [L[7] for L in tr])
    # bands: one leg per match x market key x side x band (lowest chance kept)
    pick = {}
    for L in legs:
        w = platt.get(f"{L[0]}|{L[1]}")
        if not w:
            continue
        p = apply(w, feats(L[5], L[6]))
        if p < .70:
            continue
        k = (L[9], L[1], L[3] if L[2] not in ("cs20", "cs02", "aset", "bset") else L[2], band(p))
        if k not in pick or p < pick[k][0]:
            pick[k] = (p, L)
    calib = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0]))
    brier = collections.defaultdict(lambda: [0.0, 0])
    for (mid, mkk, side, b), (p, L) in pick.items():
        names = [f"{L[0]}|{mkk}"] + ([f"{L[0]}|{mkk}|{L[4]:g}"] if L[4] is not None else [])
        for name in names + [n + " TEST" for n in names if L[8]]:
            calib[name][b][0] += L[7]; calib[name][b][1] += 1
    # brier on all TEST legs (calibrated), for the record
    for L in legs:
        w = platt.get(f"{L[0]}|{L[1]}")
        if w and L[8]:
            p = apply(w, feats(L[5], L[6])); bb = brier[f"{L[0]}|{L[1]}"]; bb[0] += (p - L[7]) ** 2; bb[1] += 1
    calib = {k: dict(v) for k, v in calib.items()}
    status = {}
    lines = []
    for name in sorted(k for k in calib if not k.endswith(" TEST") and k.count("|") == 1):
        C, T = calib[name], calib.get(name + " TEST", {})
        t1, t2 = threshold(C, T, .82), threshold(C, T, .78)
        status[name] = {"tier1_from": t1[0] if t1 else None, "tier2_from": t2[0] if t2 else None,
                        "tier1": t1, "tier2": t2}
        cells = " | ".join(f"{b}: {C[b][0] / C[b][1]:.1%} n{C[b][1]} (T {T[b][0] / T[b][1]:.0%} n{T[b][1]})"
                           if b in C and b in T and T[b][1] else f"{b}: {C[b][0] / C[b][1]:.1%} n{C[b][1]}"
                           for b in BANDS if b in C)
        verdict = (f"TIER 1 from {t1[0]}: {t1[2]} legs {t1[1] / t1[2]:.1%}, TEST {t1[4]} {t1[3] / t1[4]:.1%}" if t1 else
                   f"Tier 2 from {t2[0]}: {t2[2]} legs {t2[1] / t2[2]:.1%}, TEST {t2[4]} {t2[3] / t2[4]:.1%}" if t2 else "FAIL")
        lines.append(f"{name:<40} {verdict}\n      {cells}")
    lines.append("\nPer line (games markets are tiered PER LINE: the family pool mixes easy and hard lines):")
    for name in sorted(k for k in calib if not k.endswith(" TEST") and k.count("|") == 2):
        C, T = calib[name], calib.get(name + " TEST", {})
        t1, t2 = threshold(C, T, .82), threshold(C, T, .78)
        status[name] = {"tier1_from": t1[0] if t1 else None, "tier2_from": t2[0] if t2 else None, "tier1": t1, "tier2": t2}
        if t1 or t2:
            t = t1 or t2
            lines.append(f"  {name:<44} {'TIER 1' if t1 else 'Tier 2'} from {t[0]}: {t[2]} legs {t[1] / t[2]:.1%}, "
                         f"TEST {t[4]} {t[3] / t[4]:.1%}" + (f"  (Tier 2 from {t2[0]})" if t1 and t2 and t2[0] != t1[0] else ""))
    print("\n".join(lines))
    out = {"made": str(__import__("datetime").date.today()), "test_from_ts": cut, "scored_matches": len(scored),
           "params": {"MIN_RES": MIN_RES, "MIN_STATS": MIN_STATS}, "platt": platt, "calib": calib, "status": status,
           "brier_test": {k: v[0] / v[1] for k, v in brier.items() if v[1]}}
    CALIB.write_text(json.dumps(out, indent=1))
    (HERE / "reports" / "tennis_utr_backtest_out.txt").write_text("\n".join(lines), encoding="utf-8")
    print("wrote", CALIB)


if __name__ == "__main__":
    run()
