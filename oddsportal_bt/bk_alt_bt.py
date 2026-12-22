"""Basketball ALTERNATIVE lines backtest: totals (FT incl OT, 1st half, 1st quarter) and handicaps (FT, 1st half).

op_backtest.db holds every alt line each OddsPortal book priced at the close (about 14k games). For every .5 line and
both sides:  p = de-margined chance from that book's two prices (median over books),  won = real result.
Bins p (the bookmaker's own fair chance) 0.70-0.92 and prints, per market/side: n, real win rate, TRAIN / TEST
(TEST = games from 1 Jul 2025) and the average return at the median book price in the 1.20-1.45 band.
The live rule this supports: turn SportyBet's own alt-line price into a fair chance, look up the REAL win rate for that
chance here, and book only if real >= tier bar and real x SportyBet price >= 1.02.

    python bk_alt_bt.py            -> reports/bk_alt_calib.json, printout reports/bk_alt_bt_out.txt
"""
import datetime as dt, json, sqlite3, statistics as st
from collections import defaultdict

T = dt.datetime(2025, 7, 1).timestamp()
BINS = [round(0.70 + 0.02 * i, 2) for i in range(12)]  # 0.70 .. 0.92


def main():
    c = sqlite3.connect("op_backtest.db")
    games = {e: (ts, h, a, p, lg) for e, ts, h, a, p, lg in c.execute(
        "select eid,ts,ft_h,ft_a,partial,league from matches where sport='basketball' and ft_h is not null")}
    R = defaultdict(lambda: [0, 0, 0.0, 0])  # n, won, sum(won*price) for price 1.20-1.45, n in that price band
    for eid, bt, scope, line, close in c.execute("select eid,bt,scope,line,close from odds where bt in (2,5) and scope in (1,3,8)"):
        g = games.get(eid)
        if not g or line is None or abs(line * 2 % 2 - 1) > 1e-9:  # only .5 lines (no push)
            continue
        ts, h, a, part, lg = g
        try:
            q = [tuple(int(x) for x in s.split(":")) for s in (part or "").split(", ")]
        except ValueError:
            continue
        if scope == 1:
            hh, aa = h, a
        elif len(q) >= 4 and scope == 3:
            hh, aa = q[0][0] + q[1][0], q[0][1] + q[1][1]
        elif len(q) >= 4 and scope == 8:
            hh, aa = q[0]
        else:
            continue
        d = [v for v in json.loads(close).values() if isinstance(v, list) and len(v) == 2 and v[0] > 1 and v[1] > 1]
        if not d:
            continue
        p1 = st.median((1 / x) / (1 / x + 1 / y) for x, y in d)
        pr = (st.median(x for x, y in d), st.median(y for x, y in d))
        sc = {1: "FT", 3: "1H", 8: "Q1"}[scope]
        if bt == 2:
            mk = f"{sc} total"
            sides = (("Over", p1, hh + aa > line, pr[0]), ("Under", 1 - p1, hh + aa < line, pr[1]))
        else:
            mk = f"{sc} handicap"
            hw = hh + line > aa  # home with handicap `line`
            sides = (("home" + (" +" if line > 0 else " -"), p1, hw, pr[0]), ("away" + (" +" if line < 0 else " -"), 1 - p1, not hw, pr[1]))
        for side, p, won, price in sides:
            b = next((b for b in reversed(BINS) if p >= b), None)
            if b is None or p >= 0.94:
                continue
            for per in ("all", "test" if ts >= T else "train"):
                r = R[(mk, side, b, per)]
                r[0] += 1; r[1] += won
                if 1.20 <= price <= 1.45:
                    r[2] += won * price; r[3] += 1
    out, lines = {}, []
    for mk, side in sorted({k[:2] for k in R}):
        lines.append(f"\n== {mk} {side}  (book fair chance -> real win rate; return at book price 1.20-1.45)")
        for b in BINS:
            al, tr, te = (R.get((mk, side, b, x), [0, 0, 0, 0]) for x in ("all", "train", "test"))
            if al[0] < 50:
                continue
            f = lambda r: f"{r[1] / r[0]:.1%} (n={r[0]})" if r[0] else "-"
            ret = f"{al[2] / al[3] - 1:+.1%} (n={al[3]})" if al[3] else "-"
            lines.append(f"  fair {b:.2f}-{b + .02:.2f}: all {f(al)}  TRAIN {f(tr)}  TEST {f(te)}  ret@1.20-1.45 {ret}")
            out[f"{mk}|{side}|{b:.2f}"] = {"n": al[0], "won": al[1] / al[0], "train": tr[1] / tr[0] if tr[0] else None,
                                            "test": te[1] / te[0] if te[0] else None, "n_test": te[0],
                                            "ret_short": al[2] / al[3] - 1 if al[3] else None, "n_short": al[3]}
    txt = "\n".join(lines)
    print(txt)
    open("reports/bk_alt_bt_out.txt", "w", encoding="utf-8").write(txt)
    json.dump(out, open("reports/bk_alt_calib.json", "w"), indent=1)


if __name__ == "__main__":
    main()
