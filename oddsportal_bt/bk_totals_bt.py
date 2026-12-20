"""Basketball totals backtest: full game, 1st half, 1st quarter (OddsPortal, ~14k games, 4 seasons).

A) Off-market test: for every line, the consensus fair P(over) = median of the de-vigged prices of all books (>=4).
   A book's price is a bet when it beats that fair chance by >= EDGE. Paid at that book's price.
   Rules are judged on old seasons and checked on the newest (TEST seasons). Soft books stand in for SportyBet.
B) Plain main-line Over / Under by period, league, line movement (open -> close consensus).

  python bk_totals_bt.py
"""
import collections, json, re, sqlite3, statistics
from pathlib import Path

HERE = Path(__file__).parent
SCOPES = {1: "full game", 3: "1st half", 8: "1st quarter"}
NAMES = {"417": "1xBet", "500": "22Bet", "997": "Stake", "550": "GGBET", "1193": "Rainbet", "575": "BetInAsia",
         "44": "Betfair", "18": "Pinnacle", "16": "bet365"}


def result_points(scope, ft_h, ft_a, partial):
    q = [(int(a), int(b)) for a, b in re.findall(r"(\d+):(\d+)", partial or "")]
    if scope == 1:
        return None if ft_h is None else ft_h + ft_a
    if scope == 3:
        return sum(a + b for a, b in q[:2]) if len(q) >= 4 else None
    return q[0][0] + q[0][1] if len(q) >= 4 else None


def fair2(o, u):
    a, b = 1 / o, 1 / u
    return a / (a + b)


def load():
    con = sqlite3.connect(HERE / "op_backtest.db")
    games = {eid: (lg, season, fh, fa, p) for eid, lg, season, fh, fa, p in con.execute(
        "SELECT eid, league_url, season, ft_h, ft_a, partial FROM matches WHERE sport='basketball'")}
    seasons = sorted({g[1] or "" for g in games.values()})
    rows = collections.defaultdict(list)  # (eid, scope) -> [(line, close dict, open dict)]
    for eid, scope, line, close, op in con.execute("SELECT eid, scope, line, close, open FROM odds WHERE bt=2 AND scope IN (1,3,8)"):
        if eid in games:
            rows[(eid, scope)].append((line, json.loads(close or "{}"), json.loads(op or "{}")))
    return games, seasons, rows


def season_key(s):
    m = re.findall(r"\d{4}", s or "")
    return int(m[-1]) if m else 9999  # no year in the URL = current season


def main():
    games, _, rows = load()
    last = max(season_key(g[1]) for g in games.values())
    TEST = lambda s: season_key(s) >= 2026  # 2025/26 + current season = test
    bets = []    # off-market bets
    plain = []   # main line results
    for (eid, scope), L in rows.items():
        lg, season, fh, fa, p = games[eid]
        pts = result_points(scope, fh, fa, p)
        if pts is None:
            continue
        test = TEST(season)
        best_main = None
        for line, close, op in L:
            pr = [(bk, v) for bk, v in close.items() if isinstance(v, list) and len(v) == 2 and v[0] > 1 and v[1] > 1]
            if len(pr) < 4:
                continue
            fair = statistics.median(fair2(o, u) for _, (o, u) in pr)
            if pts == line:
                continue
            over_won = pts > line
            for bk, (o, u) in pr:
                for side, price, pw, won in (("Over", o, fair, over_won), ("Under", u, 1 - fair, not over_won)):
                    ev = pw * price - 1
                    if ev >= 0.03:
                        bets.append({"scope": scope, "bk": bk, "side": side, "ev": ev, "p": pw, "price": price,
                                     "won": won, "test": test, "lg": lg, "gap": abs(fair - 0.5)})
            d = abs(fair - 0.5)
            if best_main is None or d < best_main[0]:
                # line movement: consensus open fair at the same line
                po = [fair2(*v) for v in op.values() if isinstance(v, list) and len(v) == 2 and v[0] > 1 and v[1] > 1]
                avg_o = statistics.mean(o for _, (o, u) in pr)
                avg_u = statistics.mean(u for _, (o, u) in pr)
                best_main = (d, line, fair, statistics.median(po) if len(po) >= 3 else None, avg_o, avg_u, over_won)
        if best_main:
            _, line, fair, fopen, ao, au, ow = best_main
            plain.append({"scope": scope, "lg": lg, "test": test, "fair": fair, "open": fopen, "ao": ao, "au": au, "over": ow})

    def summ(sel, label):
        if not sel:
            return
        n = len(sel)
        w = sum(b["won"] for b in sel)
        roi = sum((b["price"] - 1) if b["won"] else -1 for b in sel) / n
        exp = sum(b["p"] for b in sel) / n
        print(f"  {label:<44} n={n:6d} won {w/n:6.1%} exp {exp:6.1%} ROI {roi:+6.1%}")

    print("=== A) OFF-MARKET PRICES (book beats consensus fair chance), paid at that book")
    for scope in SCOPES:
        print(f"\n-- {SCOPES[scope]}")
        for lo, hi in ((0.03, 0.06), (0.06, 0.10), (0.10, 0.20), (0.20, 9)):
            for t in (False, True):
                sel = [b for b in bets if b["scope"] == scope and lo <= b["ev"] < hi and b["test"] == t]
                summ(sel, f"edge {lo:.0%}-{hi if hi < 9 else 'up'} {'TEST' if t else 'train'}")
        for side in ("Over", "Under"):
            for t in (False, True):
                sel = [b for b in bets if b["scope"] == scope and b["side"] == side and 0.05 <= b["ev"] < 0.20 and b["test"] == t]
                summ(sel, f"{side} edge 5-20% {'TEST' if t else 'train'}")
        by = collections.defaultdict(list)
        for b in bets:
            if b["scope"] == scope and 0.05 <= b["ev"] < 0.20:
                by[b["bk"]].append(b)
        for bk, sel in sorted(by.items(), key=lambda kv: -len(kv[1]))[:8]:
            summ(sel, f"book {NAMES.get(bk, bk)} edge 5-20% (all seasons)")

    print("\n=== B) PLAIN MAIN LINE (line nearest 50/50), paid at AVERAGE price")
    for scope in SCOPES:
        print(f"\n-- {SCOPES[scope]}")
        for side in ("Over", "Under"):
            for t in (False, True):
                sel = [r for r in plain if r["scope"] == scope and r["test"] == t]
                if not sel:
                    continue
                w = sum(r["over"] == (side == "Over") for r in sel)
                roi = sum(((r["ao"] if side == "Over" else r["au"]) - 1) if r["over"] == (side == "Over") else -1 for r in sel) / len(sel)
                print(f"  {side:<5} {'TEST' if t else 'train'} n={len(sel):6d} won {w/len(sel):6.1%} ROI {roi:+6.1%}")
        # line movement: consensus moved toward Over by >= 4 pts of probability from open to close -> follow / fade
        for mv in ("toward Over", "toward Under"):
            for side in ("Over", "Under"):
                for t in (False, True):
                    sel = [r for r in plain if r["scope"] == scope and r["test"] == t and r["open"] is not None and
                           ((r["fair"] - r["open"] >= 0.04) if mv == "toward Over" else (r["open"] - r["fair"] >= 0.04))]
                    if len(sel) < 100:
                        continue
                    w = sum(r["over"] == (side == "Over") for r in sel)
                    roi = sum(((r["ao"] if side == "Over" else r["au"]) - 1) if r["over"] == (side == "Over") else -1 for r in sel) / len(sel)
                    print(f"  moved {mv:<12} bet {side:<5} {'TEST' if t else 'train'} n={len(sel):5d} won {w/len(sel):6.1%} ROI {roi:+6.1%}")
        # leagues: main-line Under / Over by league (all seasons, n>=300)
        by = collections.defaultdict(list)
        for r in plain:
            if r["scope"] == scope:
                by[r["lg"]].append(r)
        out = []
        for lg, sel in by.items():
            if len(sel) < 300:
                continue
            for side in ("Over", "Under"):
                tr = [r for r in sel if not r["test"]]
                te = [r for r in sel if r["test"]]
                f = lambda S: sum(((r["ao"] if side == "Over" else r["au"]) - 1) if r["over"] == (side == "Over") else -1 for r in S) / max(len(S), 1)
                out.append((f(tr), f(te), len(tr), len(te), lg, side))
        for a, b, n0, n1, lg, side in sorted(out, reverse=True)[:6]:
            print(f"  best league {side:<5} train {a:+6.1%} (n={n0}) | TEST {b:+6.1%} (n={n1}) | {lg}")


if __name__ == "__main__":
    main()
