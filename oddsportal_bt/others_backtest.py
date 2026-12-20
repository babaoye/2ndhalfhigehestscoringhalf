"""DATA_GAPS B8-B10: volleyball, handball, rugby union (OddsPortal, op_backtest.db, read-only).

VOLLEYBALL (best of 5 sets): per-set chance p from the fair match price (median over bookmakers, de-vigged), sets
  treated as independent (as the tennis set test). Events: favourite / underdog to win a set, no 5th set,
  4+ sets, favourite -1.5 sets, underdog +1.5 sets, favourite wins the 1st set.
HANDBALL / RUGBY: team form (last 10 league games: for, against, goal-diff), OLS fitted on TRAIN only, normal errors:
  team total, match total, 1st-half total Over/Under at lines spread around the model mean, and handicap
  (+X.5 for each side). Double Chance (home or draw / draw or away) from the fair 1X2 price.

TRAIN = before 2025-07-01, TEST = after. Results go into reports/gaps_calib.json (same format as gaps_backtest.py).

  python others_backtest.py
"""
import collections, datetime as dt, json, math, sqlite3, statistics as S

import numpy as np

import gaps_backtest as G
from pathlib import Path

HERE = Path(__file__).parent
TEST = G.FT_TEST.timestamp()
Phi = lambda x: 0.5 * (1 + math.erf(x / math.sqrt(2)))


def con():
    return sqlite3.connect(f"file:{(HERE / 'op_backtest.db').as_posix()}?mode=ro", uri=True, timeout=60)


def fair_price(close_json, n):
    """median de-vigged probabilities over bookmakers with a sane price set, or None."""
    P = []
    for v in json.loads(close_json).values():
        if len(v) != n or not all(v) or min(v) <= 1.02:
            continue
        s = sum(1 / x for x in v)
        if 1.0 <= s <= 1.15:
            P.append([(1 / x) / s for x in v])
    if len(P) < 2:
        return None
    return [S.median(p[i] for p in P) for i in range(n)]


def lg_of(u):
    return (u or "").strip("/").split("/", 1)[-1]


# ------------------------------------------------------------------ volleyball
def volleyball():
    c = con()
    odds = {e: x for e, x in c.execute("SELECT o.eid, o.close FROM odds o JOIN matches m USING(eid) WHERE m.sport='volleyball' AND o.bt=3")}
    rows = c.execute("SELECT eid, league_url, ts, ft_h, ft_a, partial FROM matches WHERE sport='volleyball' AND ft_h IS NOT NULL").fetchall()
    n = 0
    for eid, lg, ts, h, a, partial in rows:
        f = fair_price(odds[eid], 2) if eid in odds else None
        sets = [tuple(map(int, s.split(":"))) for s in (partial or "").split(", ") if ":" in s]
        if not f or max(h, a) != 3 or len(sets) != h + a:
            continue
        n += 1
        part = "TEST" if ts >= TEST else "train"
        fav_home = f[0] >= f[1]
        pm = max(f)
        lo, hi = 0.0, 1.0
        for _ in range(40):  # best of 5: P(match) = p^3 (1 + 3q + 6q^2)
            p = (lo + hi) / 2; q = 1 - p
            lo, hi = (p, hi) if p ** 3 * (1 + 3 * q + 6 * q * q) < pm else (lo, p)
        p = (lo + hi) / 2; q = 1 - p
        fs, ds = (h, a) if fav_home else (a, h)
        fav_s1 = (sets[0][0] > sets[0][1]) == fav_home
        L = lg_of(lg)
        G.rec("volleyball", "fav to win a set", 1 - q ** 3, fs >= 1, part, L)
        G.rec("volleyball", "dog to win a set", 1 - p ** 3, ds >= 1, part, L)
        G.rec("volleyball", "no 5th set (Under 4.5 sets)", 1 - 6 * p * p * q * q, h + a < 5, part, L)
        G.rec("volleyball", "4+ sets (Over 3.5 sets)", 1 - p ** 3 - q ** 3, h + a >= 4, part, L)
        G.rec("volleyball", "fav -1.5 sets", p ** 3 + 3 * p ** 3 * q, fs == 3 and ds <= 1, part, L)
        G.rec("volleyball", "dog +1.5 sets", 1 - p ** 3 - 3 * p ** 3 * q, not (fs == 3 and ds <= 1), part, L)
        G.rec("volleyball", "fav wins 1st set", p, fav_s1, part, L)
        G.rec("volleyball", "fav wins match (odds)", pm, fs == 3, part, L)
    print(f"== VOLLEYBALL {n} matches with clean prices")


# ------------------------------------------------------------------ handball / rugby (form model)
LINES = {"handball": {"team": range(-6, 7), "match": range(-10, 11, 2), "1H": range(-6, 7, 2), "hcp": [1.5, 2.5, 3.5, 4.5, 5.5, 6.5, 7.5]},
         "rugby-union": {"team": range(-14, 15, 2), "match": range(-20, 21, 4), "1H": range(-12, 13, 4), "hcp": [3.5, 6.5, 9.5, 12.5, 15.5, 20.5]}}


def form_sport(sport):
    c = con()
    odds = {e: x for e, x in c.execute("SELECT o.eid, o.close FROM odds o JOIN matches m USING(eid) WHERE m.sport=? AND o.bt=1", (sport,))}
    rows = c.execute("SELECT eid, league_url, ts, home, away, ft_h, ft_a, partial FROM matches WHERE sport=? AND ft_h IS NOT NULL ORDER BY ts", (sport,)).fetchall()
    hist = collections.defaultdict(lambda: collections.deque(maxlen=10))
    feats = []
    for eid, lg, ts, h, a, fh, fa, partial in rows:
        halves = [tuple(map(int, s.split(":"))) for s in (partial or "").split(", ") if ":" in s]
        h1 = halves[0] if halves else None
        H, A = hist[(lg, h)], hist[(lg, a)]
        if len(H) >= 5 and len(A) >= 5:
            m = lambda D, i: S.mean(x[i] for x in D)
            gd = lambda D: m(D, 0) - m(D, 1)
            h1f = lambda D, i: S.mean(x[2 + i] for x in D if x[2] is not None) if sum(x[2] is not None for x in D) >= 5 else None
            feats.append(dict(eid=eid, lg=lg_of(lg), ts=ts, act=(fh, fa), h1=h1,
                              xh=[1, m(H, 0), m(A, 1), gd(H) - gd(A)], xa=[1, m(A, 0), m(H, 1), gd(A) - gd(H)],
                              x1h=[1, h1f(H, 0), h1f(A, 1), h1f(A, 0), h1f(H, 1)]))
        hist[(lg, h)].append((fh, fa, h1[0] if h1 else None, h1[1] if h1 else None))
        hist[(lg, a)].append((fa, fh, h1[1] if h1 else None, h1[0] if h1 else None))
    tr = [f for f in feats if f["ts"] < TEST]
    fit = {}
    for side, key in ((0, "xh"), (1, "xa")):
        X = np.array([f[key] for f in tr], float); y = np.array([f["act"][side] for f in tr], float)
        b = np.linalg.lstsq(X, y, rcond=None)[0]; fit[side] = (b, float(np.std(y - X @ b)))
    t1 = [f for f in tr if f["h1"] and None not in f["x1h"]]
    X = np.array([f["x1h"] for f in t1], float); y = np.array([sum(f["h1"]) for f in t1], float)
    b1 = np.linalg.lstsq(X, y, rcond=None)[0]; sd1 = float(np.std(y - X @ b1))
    # correlation of home/away residuals (for match total and handicap sd)
    rh = [f["act"][0] - float(np.dot(fit[0][0], f["xh"])) for f in tr]; ra = [f["act"][1] - float(np.dot(fit[1][0], f["xa"])) for f in tr]
    rho = float(np.corrcoef(rh, ra)[0, 1])
    sdt = math.sqrt(fit[0][1] ** 2 + fit[1][1] ** 2 + 2 * rho * fit[0][1] * fit[1][1])
    sdd = math.sqrt(fit[0][1] ** 2 + fit[1][1] ** 2 - 2 * rho * fit[0][1] * fit[1][1])
    print(f"== {sport.upper()} {len(feats)} matches with form (train {len(tr)}); sd team {fit[0][1]:.1f}/{fit[1][1]:.1f}, "
          f"rho {rho:.2f}, sd total {sdt:.1f}, sd diff {sdd:.1f}, sd 1H total {sd1:.1f}")
    Lz = LINES[sport]
    for f in feats:
        part = "TEST" if f["ts"] >= TEST else "train"
        mh, ma = float(np.dot(fit[0][0], f["xh"])), float(np.dot(fit[1][0], f["xa"]))
        for who, mu, sd, val in (("home", mh, fit[0][1], f["act"][0]), ("away", ma, fit[1][1], f["act"][1])):
            for k in Lz["team"]:
                L = math.floor(mu) + k + 0.5
                po = 1 - Phi((L - mu) / sd)
                G.rec(sport, "team total Over", po, val > L, part, f["lg"]); G.rec(sport, "team total Under", 1 - po, val < L, part, f["lg"])
        tot = sum(f["act"])
        for k in Lz["match"]:
            L = math.floor(mh + ma) + k + 0.5
            po = 1 - Phi((L - mh - ma) / sdt)
            G.rec(sport, "match total Over", po, tot > L, part, f["lg"]); G.rec(sport, "match total Under", 1 - po, tot < L, part, f["lg"])
        if f["h1"] and None not in f["x1h"]:
            mu1 = float(np.dot(b1, f["x1h"]))
            for k in Lz["1H"]:
                L = math.floor(mu1) + k + 0.5
                po = 1 - Phi((L - mu1) / sd1)
                G.rec(sport, "1H total Over", po, sum(f["h1"]) > L, part, f["lg"]); G.rec(sport, "1H total Under", 1 - po, sum(f["h1"]) < L, part, f["lg"])
        d, dm = f["act"][0] - f["act"][1], mh - ma
        for L in Lz["hcp"]:
            G.rec(sport, f"handicap home +{L}", 1 - Phi((-L - dm) / sdd), d > -L, part, f["lg"])
            G.rec(sport, f"handicap away +{L}", Phi((L - dm) / sdd), d < L, part, f["lg"])
        G.rec(sport, "home win (form)", 1 - Phi((0.5 - dm) / sdd), d > 0, part, f["lg"])  # odds-free favourite test
        G.rec(sport, "away win (form)", Phi((-0.5 - dm) / sdd), d < 0, part, f["lg"])
        fp = fair_price(odds[f["eid"]], 3) if f["eid"] in odds else None
        if fp:
            G.rec(sport, "DC home or draw (odds)", fp[0] + fp[1], d >= 0, part, f["lg"])
            G.rec(sport, "DC draw or away (odds)", fp[1] + fp[2], d <= 0, part, f["lg"])
            G.rec(sport, "favourite wins (odds)", max(fp[0], fp[2]), (d > 0) if fp[0] >= fp[2] else (d < 0), part, f["lg"])


if __name__ == "__main__":
    volleyball()
    form_sport("handball")
    form_sport("rugby-union")
    G.report()
