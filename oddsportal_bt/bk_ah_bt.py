"""Basketball handicap (spread) + moneyline + totals 'steam' backtest on OddsPortal (4 seasons).

Main line = line nearest 50/50 on the closing consensus. Paid at the AVERAGE closing price (SportyBet proxy).
Angles: home/away, favourite/underdog, spread size, open->close movement (follow / fade), 1st half and full game.
Train = older seasons, TEST = 2025/26 + current.

  python bk_ah_bt.py
"""
import collections, json, re, sqlite3, statistics
from pathlib import Path

from bk_totals_bt import season_key, fair2

HERE = Path(__file__).parent


def pts(scope, fh, fa, p):
    q = [(int(a), int(b)) for a, b in re.findall(r"(\d+):(\d+)", p or "")]
    if scope == 1:
        return None if fh is None else (fh, fa)
    if scope == 3 and len(q) >= 4:
        return (q[0][0] + q[1][0], q[0][1] + q[1][1])
    return None


def main():
    con = sqlite3.connect(HERE / "op_backtest.db")
    games = {e: r for e, *r in con.execute("SELECT eid, league_url, season, ft_h, ft_a, partial FROM matches WHERE sport='basketball'")}
    rows = collections.defaultdict(list)
    for eid, scope, bt, line, close, op in con.execute("SELECT eid, scope, bt, line, close, open FROM odds WHERE bt IN (2,3,5) AND scope IN (1,3)"):
        if eid in games:
            rows[(eid, scope, bt)].append((line, json.loads(close or "{}"), json.loads(op or "{}")))
    bets = []
    for (eid, scope, bt), L in rows.items():
        lg, season, fh, fa, p = games[eid]
        s = pts(scope, fh, fa, p)
        if s is None:
            continue
        h, a = s
        best = None
        for line, close, op in L:
            cl = [v for v in close.values() if isinstance(v, list) and len(v) == 2 and v[0] > 1 and v[1] > 1]
            if len(cl) < 4:
                continue
            f = statistics.median(fair2(*v) for v in cl)
            if best is None or abs(f - 0.5) < abs(best[1] - 0.5):
                po = [fair2(*v) for v in op.values() if isinstance(v, list) and len(v) == 2 and v[0] > 1 and v[1] > 1]
                best = (line, f, statistics.median(po) if len(po) >= 3 else None,
                        statistics.mean(v[0] for v in cl), statistics.mean(v[1] for v in cl), max(v[0] for v in cl), max(v[1] for v in cl))
        if not best:
            continue
        line, f, fo, a0, a1, m0, m1 = best
        if bt == 5:
            m = h + line - a
            if m == 0:
                continue
            first_won = m > 0
        elif bt == 2:
            if h + a == line:
                continue
            first_won = h + a > line
        else:
            if h == a:
                continue
            first_won = h > a
        bets.append({"scope": scope, "bt": bt, "lg": lg, "test": season_key(season) >= 2026, "line": line, "f": f, "fo": fo,
                     "a": (a0, a1), "mx": (m0, m1), "w": first_won})

    out = []

    def rep(label, sel, side):  # side 0 = first outcome (home / over), 1 = second
        for t in (False, True):
            S = [b for b in sel if b["test"] == t]
            if len(S) < 80:
                return
        res = []
        for t in (False, True):
            S = [b for b in sel if b["test"] == t]
            won = [b["w"] == (side == 0) for b in S]
            roi = sum((b["a"][side] - 1) if w else -1 for b, w in zip(S, won)) / len(S)
            roim = sum((b["mx"][side] - 1) if w else -1 for b, w in zip(S, won)) / len(S)
            res.append((len(S), sum(won) / len(S), roi, roim))
        flag = "  <== holds" if res[0][2] > 0 and res[1][2] > 0 else ""
        out.append(f"{label:<60} train n={res[0][0]:5d} won {res[0][1]:.1%} ROI {res[0][2]:+.1%} (best price {res[0][3]:+.1%}) | "
                   f"TEST n={res[1][0]:5d} won {res[1][1]:.1%} ROI {res[1][2]:+.1%} (best {res[1][3]:+.1%}){flag}")

    SC = {1: "FT", 3: "1H"}
    BT = {5: ("spread", "home", "away"), 2: ("total", "Over", "Under"), 3: ("moneyline", "home", "away")}
    for scope in (1, 3):
        for bt in (5, 3, 2):
            B = [b for b in bets if b["scope"] == scope and b["bt"] == bt]
            if not B:
                continue
            name, s0, s1 = BT[bt]
            out.append(f"\n-- {SC[scope]} {name}: {len(B)} games")
            for side, sn in ((0, s0), (1, s1)):
                rep(f"{SC[scope]} {name} {sn} (all)", B, side)
                for th in (0.03, 0.05, 0.08, 0.12):
                    rep(f"{SC[scope]} {name} {sn} after line moved >= {th:.0%} TOWARD it", [b for b in B if b["fo"] is not None and
                        ((b["f"] - b["fo"]) if side == 0 else (b["fo"] - b["f"])) >= th], side)
                    rep(f"{SC[scope]} {name} {sn} after line moved >= {th:.0%} AWAY from it", [b for b in B if b["fo"] is not None and
                        ((b["fo"] - b["f"]) if side == 0 else (b["f"] - b["fo"])) >= th], side)
                if bt == 5:
                    for lo, hi in ((0, 4), (4, 8), (8, 13), (13, 40)):
                        rep(f"{SC[scope]} spread {sn} when home line {'-' if True else ''}{lo}..{hi} (home fav)", [b for b in B if -hi < b["line"] <= -lo], side)
                        rep(f"{SC[scope]} spread {sn} when home line +{lo}..{hi} (home dog)", [b for b in B if lo <= b["line"] < hi], side)
                if bt == 3:
                    for lo, hi in ((0.5, 0.6), (0.6, 0.7), (0.7, 0.8), (0.8, 0.9), (0.9, 1)):
                        rep(f"{SC[scope]} moneyline {sn} when HOME chance {lo:.0%}-{hi:.0%}", [b for b in B if lo <= b["f"] < hi], side)
                        rep(f"{SC[scope]} moneyline {sn} when AWAY chance {lo:.0%}-{hi:.0%}", [b for b in B if lo <= 1 - b["f"] < hi], side)
                if bt == 2:
                    for lo, hi in ((0, 150), (150, 165), (165, 180), (180, 200), (200, 260)) if scope == 1 else ((0, 75), (75, 82), (82, 90), (90, 100), (100, 130)):
                        rep(f"{SC[scope]} total {sn} when line {lo}-{hi}", [b for b in B if lo <= b["line"] < hi], side)
    txt = "\n".join(out)
    print(txt)
    (HERE / "reports" / "bk_ah_bt.txt").write_text(txt, encoding="utf-8")


if __name__ == "__main__":
    main()
