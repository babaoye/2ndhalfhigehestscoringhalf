"""Backtest ESPN's pre-game win probability (BPI Matchup Predictor) against results and bookmaker closing prices.

Input: ../tracking/espn_bpi/{nba,mens-college-basketball}.jsonl (espn_bpi_collect.py), op_backtest.db moneyline
(bt=3 scope=1, incl. OT). TEST = games from 1 Jul 2025.
Prints:
 1. ESPN calibration: favourite's ESPN chance band -> real win rate (TRAIN / TEST).
 2. Leakage check: Brier score of ESPN vs the de-margined market on the same games (ESPN far better = leaked results).
 3. The rule that matters: ESPN chance >= X AND ESPN above the market by >= d -> real win rate, market fair chance,
    return at the median closing price.

    python espn_bpi_bt.py
"""
import datetime as dt, json, sqlite3, statistics as st
from collections import defaultdict
from pathlib import Path

from book_favs import sim

T = dt.datetime(2025, 7, 1, tzinfo=dt.timezone.utc)
DIR = Path(__file__).parent.parent / "tracking" / "espn_bpi"


def load_op():
    c = sqlite3.connect("op_backtest.db")
    rows = defaultdict(list)
    for ts, h, a, fh, fa, close in c.execute(
            "select m.ts,m.home,m.away,m.ft_h,m.ft_a,o.close from odds o join matches m using(eid) "
            "where m.sport='basketball' and m.country='USA' and o.bt=3 and o.scope=1 and m.ft_h is not null"):
        d = [v for v in json.loads(close).values() if isinstance(v, list) and len(v) == 2 and v[0] > 1 and v[1] > 1]
        if len(d) < 2:
            continue
        day = dt.datetime.fromtimestamp(ts, dt.timezone.utc).date()
        rows[day].append({"home": h, "away": a, "hs": fh, "as": fa,
                          "mh": st.mean((1 / x) / (1 / x + 1 / y) for x, y in d),
                          "ph": st.median(x for x, y in d), "pa": st.median(y for x, y in d)})
    return rows


def main():
    op = load_op()
    games = []
    for lg in ("nba", "mens-college-basketball"):
        f = DIR / f"{lg}.jsonl"
        if not f.exists():
            continue
        for l in f.open(encoding="utf-8"):
            x = json.loads(l)
            if x["hs"] == x["as"]:
                continue
            x["lg"] = lg
            x["dt"] = dt.datetime.fromisoformat(x["date"].replace("Z", "+00:00"))
            # market match: same UTC day +-1, names similar, scores equal (protects against wrong joins)
            best = None
            for k in (-1, 0, 1):
                for r in op.get(x["dt"].date() + dt.timedelta(days=k), []):
                    if r["hs"] == x["hs"] and r["as"] == x["as"] and sim(r["home"], x["home"]) + sim(r["away"], x["away"]) >= 1.3:
                        best = r
            x["m"] = best
            games.append(x)
    print(f"{len(games)} ESPN games; {sum(1 for x in games if x['m'])} matched to bookmaker closing prices")

    # 1. calibration of ESPN favourite
    bands = [(0.70, 0.80), (0.80, 0.85), (0.85, 0.90), (0.90, 0.95), (0.95, 1.01)]
    print("\n1. ESPN favourite chance -> real win rate")
    for lg in ("nba", "mens-college-basketball"):
        for lo, hi in bands:
            out = []
            for per in ("TRAIN", "TEST"):
                s = [x for x in games if x["lg"] == lg and (x["dt"] >= T) == (per == "TEST")]
                w = n = 0
                for x in s:
                    p = x["p_home"] / 100
                    pf, won = (p, x["hs"] > x["as"]) if p >= 0.5 else (1 - p, x["as"] > x["hs"])
                    if lo <= pf < hi:
                        n += 1; w += won
                out.append(f"{per} {w / n:.1%} (n={n})" if n else f"{per} -")
            print(f"  {lg[:5]} ESPN {lo:.2f}-{hi:.2f}: " + "  ".join(out))

    # 2. leakage check
    m = [x for x in games if x["m"]]
    be = sum((x["p_home"] / 100 - (x["hs"] > x["as"])) ** 2 for x in m) / max(len(m), 1)
    bm = sum((x["m"]["mh"] - (x["hs"] > x["as"])) ** 2 for x in m) / max(len(m), 1)
    print(f"\n2. Brier score on {len(m)} matched games (lower = better): ESPN {be:.4f}, market {bm:.4f}")

    # 3. ESPN above market
    print("\n3. ESPN chance >= X and ESPN - market >= d (side = the team ESPN likes)")
    for X in (0.75, 0.80, 0.85, 0.90):
        for d in (0.0, 0.03, 0.05, 0.08):
            res = defaultdict(lambda: [0, 0, 0.0, 0.0])
            for x in m:
                pe = x["p_home"] / 100
                for pe_s, pm_s, won, price in ((pe, x["m"]["mh"], x["hs"] > x["as"], x["m"]["ph"]),
                                               (1 - pe, 1 - x["m"]["mh"], x["as"] > x["hs"], x["m"]["pa"])):
                    if pe_s >= X and pe_s - pm_s >= d:
                        for per in ("ALL", "TEST" if x["dt"] >= T else "TRAIN"):
                            r = res[per]; r[0] += 1; r[1] += won; r[2] += pm_s; r[3] += won * price
            txt = "  ".join(f"{per} n={r[0]} won {r[1] / r[0]:.1%} mkt {r[2] / r[0]:.1%} ret {r[3] / r[0] - 1:+.1%}"
                            for per, r in sorted(res.items()) if r[0])
            print(f"  ESPN>={X:.2f} edge>={d:.2f}: {txt}")


if __name__ == "__main__":
    main()
