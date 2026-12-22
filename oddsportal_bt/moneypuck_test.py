"""Does MoneyPuck expected goals (xG) sharpen our NHL goal-total legs (team / match Over/Under, REGULAR TIME)?

Data
  tracking/moneypuck/shots_{YYYY}.zip  every shot attempt with MoneyPuck's xGoal, period, goal flag (YYYY = season start)
  NHL public API club schedules (cache/nhl/{TEAM}_{season}.json, same files nhl_backtest.py uses; older seasons are
  downloaded once into the same cache) -> final score + lastPeriodType (REG / OT / SO).

Definitions verified in this script (printed at the start of every run):
  - MoneyPuck shot files hold periods 1-3 + overtime (period 4; 5+ only in playoffs) but NO shootout attempts.
  - Join: NHL gameId = season * 1_000_000 + MoneyPuck game_id. Home team codes are compared on every joined game
    (MoneyPuck uses L.A / N.J / S.J / T.B in older seasons).
  - MoneyPuck regulation goals (periods 1-3) must equal the NHL regular-time score (OT/SO games: both sides = the lower
    final score, because the OT goal / shootout winner adds exactly 1 to the winner - SportyBet's rule too).
  Settlement uses the NHL API regular-time score, exactly like nhl_backtest.py.

Models (per side, mu = linear in features, goals ~ Poisson(mu); previous 10 games, need >= 6, history crosses seasons):
  OLD    reports/hockey_model.json as used live today (features: team goals-for avg, opponent goals-against avg,
         goal-difference strength gap). Reproduces reports/nhl_calib.json on 2021/22-2025/26 (checked).
  BASE   the same three features, refit on NHL 2015/16-2020/21 (isolates the effect of the refit itself).
  XG     BASE + team xG-for avg + opponent xG-against avg (regulation, last 10 games), refit on 2015/16-2020/21.
  XG20   as XG but xG averaged over the last 20 games (xG is steadier than goals).
Time split: every model is fitted on 2015/16-2020/21 only. Judged on 2021/22-2026/27 so far (ALL, never fitted on);
TEST = 2025/26 + 2026/27 so far (same TEST as nhl_props_backtest.py). The existing nhl_backtest.py has no split of its
own (its model was fitted on Sportradar data, not on these NHL games), so OLD is also out-of-sample on every row.

Pass rule (project): Tier 1 = from a band upward every band wins >= 82% with n >= 200, and TEST of those bands pooled
(n >= 100) wins >= 82%. Tier 2 = the same at 78%. A top band with n < 200 is pooled into the band below.

  python moneypuck_test.py            -> prints + reports/moneypuck_calib.json
"""
import json, math, statistics as S, time, zipfile
from collections import defaultdict, deque
from pathlib import Path

import numpy as np
import pandas as pd

from book_favs import http

HERE = Path(__file__).parent
MP = HERE.parent / "tracking" / "moneypuck"
CACHE = HERE / "cache" / "nhl"; CACHE.mkdir(parents=True, exist_ok=True)
MPC = HERE / "cache" / "moneypuck"; MPC.mkdir(parents=True, exist_ok=True)
YEARS = list(range(2015, 2027))
TRAIN_TO, ALL_FROM, TEST_FROM = 2020, 2021, 2025          # season start years
FIX = {"L.A": "LAK", "N.J": "NJD", "S.J": "SJS", "T.B": "TBL"}
BANDS = ["0.70", "0.75", "0.80", "0.85", "0.90+"]
OLD = json.load(open(HERE / "reports" / "hockey_model.json"))


# ---------------------------------------------------------------- data
def mp_games(y):
    """MoneyPuck per-game regulation goals / xG for one season (cached)."""
    f = MPC / f"games_{y}.csv"
    if f.exists():
        return pd.read_csv(f)
    cols = ["game_id", "period", "goal", "xGoal", "isHomeTeam", "shotOnEmptyNet", "isPlayoffGame", "homeTeamCode",
            "awayTeamCode", "event"]
    d = pd.read_csv(zipfile.ZipFile(MP / f"shots_{y}.zip").open(f"shots_{y}.csv"), usecols=cols)
    d = d[d.isPlayoffGame == 0]
    d["side"] = np.where(d.isHomeTeam == 1, "h", "a")
    d["reg"] = d.period <= 3
    d["sog"] = d.event.isin(["SHOT", "GOAL"]).astype(int)
    d["xg_ne"] = np.where(d.shotOnEmptyNet == 1, 0.0, d.xGoal)
    rows = []
    for gid, g in d.groupby("game_id"):
        r = {"id": y * 1_000_000 + int(gid), "home": g.homeTeamCode.iat[0], "away": g.awayTeamCode.iat[0],
             "max_period": int(g.period.max())}
        for s in ("h", "a"):
            q = g[g.side == s]; qr = q[q.reg]
            r.update({f"g_{s}": int(qr.goal.sum()), f"xg_{s}": float(qr.xGoal.sum()), f"xgne_{s}": float(qr.xg_ne.sum()),
                      f"sog_{s}": int(qr.sog.sum()), f"gall_{s}": int(q.goal.sum())})
        rows.append(r)
    out = pd.DataFrame(rows); out.to_csv(f, index=False)
    return out


def nhl_games(y):
    season = f"{y}{y + 1}"
    teams = {f.name.split("_")[0] for f in CACHE.glob("*_2025*.json")} | {"ARI", "UTA", "PHX", "ATL"}
    games = {}
    for t in sorted(teams):
        f = CACHE / f"{t}_{season}.json"
        if not f.exists() or (y >= 2026 and time.time() - f.stat().st_mtime > 12 * 3600):
            try:
                f.write_text(json.dumps(http(f"https://api-web.nhle.com/v1/club-schedule-season/{t}/{season}")))
            except Exception:
                continue
            time.sleep(0.3)
        for g in json.loads(f.read_text()).get("games", []):
            if g.get("gameType") == 2 and g.get("gameState") in ("OFF", "FINAL") and "score" in g["homeTeam"]:
                games[g["id"]] = g
    return games


def load():
    G = {}
    for y in YEARS:
        G.update(nhl_games(y))
    mp = pd.concat([mp_games(y) for y in YEARS]).set_index("id")
    rows, chk = [], defaultdict(int)
    for g in sorted(G.values(), key=lambda g: (g["gameDate"], g["id"])):
        h, a = g["homeTeam"]["abbrev"], g["awayTeam"]["abbrev"]
        fh, fa = g["homeTeam"]["score"], g["awayTeam"]["score"]
        lpt = (g.get("gameOutcome") or {}).get("lastPeriodType")
        hs, as_ = (min(fh, fa),) * 2 if lpt in ("OT", "SO") else (fh, fa)
        r = {"id": g["id"], "date": g["gameDate"], "y": g["id"] // 1_000_000, "h": h, "a": a, "hs": hs, "as": as_, "lpt": lpt}
        chk["nhl games"] += 1
        if g["id"] in mp.index:
            m = mp.loc[g["id"]]
            chk["joined"] += 1
            chk["home code matches"] += FIX.get(m.home, m.home) == h or (m.home == "ARI" and h == "UTA")
            chk["reg goals match NHL regular time"] += (m.g_h, m.g_a) == (hs, as_)
            if lpt == "OT":
                chk["OT games"] += 1; chk["OT: MP all-period goals == final"] += (m.gall_h, m.gall_a) == (fh, fa)
            if lpt == "SO":
                chk["SO games"] += 1; chk["SO: MP all-period goals == final minus shootout goal"] += \
                    (m.gall_h + (fh > fa), m.gall_a + (fa > fh)) == (fh, fa)
            if (m.g_h, m.g_a) == (hs, as_):
                r.update(xg_h=m.xg_h, xg_a=m.xg_a, xgne_h=m.xgne_h, xgne_a=m.xgne_a, sog_h=m.sog_h, sog_a=m.sog_a)
            else:
                chk["mismatch (xG not used)"] += 1
                if chk["mismatch (xG not used)"] <= 5:
                    print("  mismatch sample:", g["id"], h, a, (fh, fa, lpt), "MP reg", (m.g_h, m.g_a), "MP all", (m.gall_h, m.gall_a))
        rows.append(r)
    per = defaultdict(lambda: [0, 0])
    for r in rows:
        per[r["y"]][0] += 1; per[r["y"]][1] += "xg_h" in r
    return rows, dict(chk), {str(k): v for k, v in sorted(per.items())}


# ---------------------------------------------------------------- features
def build(rows, need_xg=True):
    """per game: feature dict per model for home/away side (prior games only)."""
    hist = defaultdict(lambda: deque(maxlen=20))
    out = []
    for r in rows:
        h, a = r["h"], r["a"]
        H, A = list(hist[h]), list(hist[a])
        H10, A10 = H[-10:], A[-10:]
        if len(H10) >= 6 and len(A10) >= 6 and (not need_xg or all(x[2] is not None for x in H10 + A10)):
            f = lambda D, i: S.mean(x[i] for x in D)
            gd = lambda D: f(D, 0) - f(D, 1)
            xg = lambda D, i: S.mean(x[i] for x in D if x[i] is not None)
            X = {}
            for side, (T, O, T20, O20) in enumerate(((H10, A10, H, A), (A10, H10, A, H))):
                base = [1, f(T, 0), f(O, 1), gd(T) - gd(O)]
                X[side] = {"BASE": base}
                if need_xg:
                    X[side].update(XG=base + [f(T, 2), f(O, 3)], XG20=base + [xg(T20, 2), xg(O20, 3)])
            out.append((r, X))
        xh = (r.get("xg_h"), r.get("xg_a"))
        hist[h].append((r["hs"], r["as"], xh[0], xh[1]))
        hist[a].append((r["as"], r["hs"], xh[1], xh[0]))
    return out


def fit(data):
    tr = [(r, X) for r, X in data if r["y"] <= TRAIN_TO]
    M = {}
    for name in ("BASE", "XG", "XG20"):
        for side, key in ((0, "hs"), (1, "as")):
            Xm = np.array([X[side][name] for r, X in tr]); y = np.array([r[key] for r, X in tr])
            b, *_ = np.linalg.lstsq(Xm, y, rcond=None)
            M[(name, side)] = b
    return M, len(tr)


def pois_cdf(k, mu):
    return sum(math.exp(-mu) * mu ** i / math.factorial(i) for i in range(int(k) + 1))


def band(p):
    return "0.90+" if p >= .90 else f"{math.floor(p * 20) / 20:.2f}"


def mus(name, X, M):
    if name == "OLD":
        out = []
        for side, key in ((0, "ft/home"), (1, "ft/away")):
            b = OLD[key]["b"]
            out.append(max(0.05, sum(c * x for c, x in zip(b, X[side]["BASE"]))))
        return out
    return [max(0.05, float(np.dot(M[(name, s)], X[s][name]))) for s in (0, 1)]


def evaluate(data, M, name):
    res = defaultdict(lambda: [0, 0])
    brier = defaultdict(lambda: [0.0, 0])
    for r, X in data:
        if r["y"] < ALL_FROM:
            continue
        part = "TEST" if r["y"] >= TEST_FROM else "early"
        m = mus(name, X, M)
        legs = []
        for side, mu in enumerate(m):
            act = r["hs"] if side == 0 else r["as"]
            legs += [("team", L, mu, act) for L in (1.5, 2.5, 3.5, 4.5)]
        legs += [("match", L, m[0] + m[1], r["hs"] + r["as"]) for L in (4.5, 5.5, 6.5, 7.5)]
        for kind, L, mu, act in legs:
            pu = pois_cdf(math.floor(L), mu)
            for k in (kind, kind + " " + part):
                brier[k][0] += (pu - (act < L)) ** 2; brier[k][1] += 1
            for sel, p, won in (("Under", pu, act < L), ("Over", 1 - pu, act > L)):
                if p < 0.70:
                    continue
                for k in (f"{kind} {sel}", f"{kind} {sel} TEST"):
                    if k.endswith("TEST") and part != "TEST":
                        continue
                    res[(k, band(p))][0] += won; res[(k, band(p))][1] += 1
                if r["y"] <= 2025:  # the exact 2021/22-2025/26 window of nhl_backtest.py (reproduction check)
                    res[(f"{kind} {sel} 2021-25", band(p))][0] += won; res[(f"{kind} {sel} 2021-25", band(p))][1] += 1
    out = defaultdict(dict)
    for (k, b), v in res.items():
        out[k][b] = v
    return dict(out), {k: round(v[0] / v[1], 5) for k, v in brier.items()}


def tier_from(C, kind, level):
    """lowest band from which every band up has n >= 200 and wins >= level, TEST pooled >= level (n >= 100).
    A top band with n < 200 is pooled into the band below it."""
    A, T = C.get(kind, {}), C.get(kind + " TEST", {})
    for i, b in enumerate(BANDS):
        up = [x for x in BANDS[i:] if A.get(x)]
        if not up or A[up[0]][1] < 200:
            continue
        # a top band with n < 200 is too small to judge alone: it is pooled into the band below it (never dropped)
        groups = []
        for x in up:
            if groups and A[x][1] < 200:
                groups[-1] = [groups[-1][0] + A[x][0], groups[-1][1] + A[x][1]]
            else:
                groups.append(list(A[x]))
        if not all(n >= 200 and w / n >= level for w, n in groups):
            continue
        tw, tn = sum(T.get(x, [0, 0])[0] for x in up), sum(T.get(x, [0, 0])[1] for x in up)
        aw, an = sum(A[x][0] for x in up), sum(A[x][1] for x in up)
        return {"from": b, "legs": an, "won": round(aw / an, 4), "test_legs": tn,
                "test_won": round(tw / tn, 4) if tn else None, "pass": tn >= 100 and tw / tn >= level}
    return None


def main():
    rows, chk, cover = load()
    print("=== Definition / join checks")
    for k, v in chk.items():
        print(f"  {k:<55} {v}")
    print("  games per season (NHL API, with MoneyPuck xG):", cover)
    data = build(rows)
    M, ntr = fit(data)
    print(f"\n{len(data)} games with >= 6 prior games for both teams; {ntr} used to fit (2015/16-2020/21)")
    for (name, side), b in M.items():
        print(f"  {name:<5} {'home' if side == 0 else 'away'} coef {np.round(b, 3).tolist()}")
    report = {"checks": chk, "coverage": cover, "coef": {f"{n}/{'home' if s == 0 else 'away'}": [float(x) for x in b] for (n, s), b in M.items()},
              "calib": {}, "brier_under": {}, "tiers": {}}
    # harness check: OLD model, history started fresh in 2021/22, no xG needed = exactly what nhl_backtest.py does
    old_ref = json.load(open(HERE / "reports" / "nhl_calib.json"))
    C0, _ = evaluate(build([r for r in rows if ALL_FROM <= r["y"] <= 2025], need_xg=False), M, "OLD")
    same = all(C0.get(f"{k} 2021-25", {}).get(b) == v for k in ("team Under", "team Over", "match Under", "match Over")
               for b, v in old_ref[f"hockey {k}"].items())
    print(f"\nHarness check - OLD model reproduces reports/nhl_calib.json exactly: {same}")
    report["old_reproduces_nhl_calib"] = same
    for name in ("OLD", "BASE", "XG", "XG20"):
        C, B = evaluate(data, M, name)
        report["calib"][name] = C; report["brier_under"][name] = B
        report["tiers"][name] = {k: {"T1": tier_from(C, k, .82), "T2": tier_from(C, k, .78)}
                                 for k in ("team Under", "team Over", "match Under", "match Over")}
    print("\n=== Real win rate by model band (ALL = 2021/22-2026/27 so far, never fitted; TEST = 2025/26+2026/27)")
    for kind in ("team Under", "team Over", "match Under", "match Over"):
        print(f"\n{kind}")
        for name in ("OLD", "BASE", "XG", "XG20"):
            C = report["calib"][name]
            cells = []
            for b in BANDS:
                w, n = C.get(kind, {}).get(b, [0, 0]); tw, tn = C.get(kind + " TEST", {}).get(b, [0, 0])
                if n:
                    cells.append(f"{b} {w / n:5.1%} n={n:<5}" + (f" T {tw / tn:4.0%}/{tn:<4}" if tn else " T   -     "))
            t1 = report["tiers"][name][kind]["T1"]
            print(f"  {name:<5} " + " | ".join(cells))
            print(f"        Tier 1: " + (f"from {t1['from']}: {t1['legs']} legs win {t1['won']:.1%}, TEST {t1['test_legs']} win "
                                         f"{t1['test_won']:.1%} -> {'PASS' if t1['pass'] else 'TEST fails'}" if t1 else "none"))
    print("\n=== Brier score of P(Under), all lines (lower = sharper)")
    for name in ("OLD", "BASE", "XG", "XG20"):
        print(f"  {name:<5} " + "  ".join(f"{k} {v:.4f}" for k, v in sorted(report["brier_under"][name].items())))
    (HERE / "reports" / "moneypuck_calib.json").write_text(json.dumps(report, indent=1, default=str))
    print("\n-> reports/moneypuck_calib.json")


if __name__ == "__main__":
    main()
