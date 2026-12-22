"""Backtest every SportyBet basketball half / quarter market we have data for (op_backtest.db: closing odds + quarter scores).

Anchors (bookmaker closing prices, live = SportyBet's own prices for the same game):
  pf = favourite's de-margined chance from the moneyline incl. OT (bt=3), T = main full-time total (bt=2, line nearest
  50/50), S = main home handicap (bt=5). Real outcomes from the quarter scores (partial).
RESULT markets (by pf band 0.50-1.00, width 0.05), favourite (fav) / underdog (dog) side:
  1X2 / DNB full time (regular time), 1st half 1X2 + DNB, 2nd half 1X2 + DNB (regular and incl. OT: the WORSE is kept),
  quarter 1-4 1X2 / DNB / +-0.5 handicap, win both halves No, win all quarters No, any team all quarters No, HT/FT fav/fav.
TOTAL markets (by r = line / expected, width 0.02): 2nd half total (reg / incl OT, worse kept), quarter 1-4 total,
  highest / lowest scoring quarter, team 1st half and team 1st quarter totals (expected from T and S).
TRAIN = before 1 Jul 2025, TEST = after. Writes reports/bk_markets_calib.json and reports/bk_markets_bt_out.txt.

    python bk_markets_bt.py
"""
import datetime as dt, json, sqlite3, statistics as st
from collections import defaultdict

T0 = dt.datetime(2025, 7, 1).timestamp()


def demarg(d):
    d = [v for v in d.values() if isinstance(v, list) and len(v) == 2 and v[0] > 1 and v[1] > 1]
    return st.mean((1 / x) / (1 / x + 1 / y) for x, y in d) if d else None


def main_line(rows):
    best = None
    for line, close in rows:
        p = demarg(json.loads(close))
        if p is not None and (best is None or abs(p - 0.5) < best[0]):
            best = (abs(p - 0.5), line)
    return best[1] if best and best[0] < 0.08 else None


def main():
    c = sqlite3.connect("op_backtest.db")
    G = {}
    for eid, ts, h, a, part in c.execute("select eid,ts,ft_h,ft_a,partial from matches where sport='basketball' and ft_h is not null and partial is not null"):
        try:
            q = [tuple(int(x) for x in s.split(":")) for s in part.split(", ")]
        except ValueError:
            continue
        if len(q) < 4 or sum(x[0] for x in q) != h or sum(x[1] for x in q) != a:
            continue
        G[eid] = {"ts": ts, "q": q}
    ml = defaultdict(list); tot = defaultdict(list); hcp = defaultdict(list)
    for eid, bt, line, close in c.execute("select eid,bt,line,close from odds where bt in (2,3,5) and scope=1"):
        if eid in G:
            (ml if bt == 3 else tot if bt == 2 else hcp)[eid].append((line, close))
    R = defaultdict(lambda: [0, 0, 0, 0])

    def add(key, won, test):
        if won is None:
            return
        r = R[key]; r[2 if test else 0] += 1; r[3 if test else 1] += bool(won)

    nres = ntot = 0
    for eid, g in G.items():
        q, test = g["q"], g["ts"] >= T0
        reg = q[:4]; ot = q[4:]
        if ml.get(eid):
            ph = demarg(json.loads(ml[eid][0][1]))
            if ph is not None:
                nres += 1
                fi = 0 if ph >= 0.5 else 1; di = 1 - fi
                pf = max(ph, 1 - ph)
                b = f"{0.025 * int(pf / 0.025):.3f}"
                F = lambda per: per[fi]; D = lambda per: per[di]
                h1 = (reg[0][0] + reg[1][0], reg[0][1] + reg[1][1])
                h2 = (reg[2][0] + reg[3][0], reg[2][1] + reg[3][1])
                h2o = (h2[0] + sum(x[0] for x in ot), h2[1] + sum(x[1] for x in ot))
                rt = (sum(x[0] for x in reg), sum(x[1] for x in reg))
                for name, per in (("FT reg", rt), ("1H", h1), ("2H reg", h2), ("2H incl OT", h2o)):
                    add(("res", f"{name} 1X2 fav", b), F(per) > D(per), test)
                    add(("res", f"{name} 1X2 dog", b), D(per) > F(per), test)
                    add(("res", f"{name} DNB fav", b), None if F(per) == D(per) else F(per) > D(per), test)
                    add(("res", f"{name} DNB dog", b), None if F(per) == D(per) else D(per) > F(per), test)
                for i, per in enumerate(reg, 1):
                    add(("res", f"Q{i} 1X2 fav", b), F(per) > D(per), test)
                    add(("res", f"Q{i} 1X2 dog", b), D(per) > F(per), test)
                    add(("res", f"Q{i} DNB fav", b), None if F(per) == D(per) else F(per) > D(per), test)
                    add(("res", f"Q{i} DNB dog", b), None if F(per) == D(per) else D(per) > F(per), test)
                    add(("res", f"Q{i} +0.5 dog", b), D(per) >= F(per), test)
                    add(("res", f"Q{i} +0.5 fav", b), F(per) >= D(per), test)
                for v2 in (h2, h2o):
                    tag = "reg" if v2 is h2 else "incl OT"
                    add(("res", f"fav win both halves No ({tag})", b), not (F(h1) > D(h1) and F(v2) > D(v2)), test)
                    add(("res", f"dog win both halves No ({tag})", b), not (D(h1) > F(h1) and D(v2) > F(v2)), test)
                add(("res", "fav win all quarters No", b), not all(F(x) > D(x) for x in reg), test)
                add(("res", "dog win all quarters No", b), not all(D(x) > F(x) for x in reg), test)
                add(("res", "any team all quarters No", b), not (all(F(x) > D(x) for x in reg) or all(D(x) > F(x) for x in reg)), test)
                full = (sum(x[0] for x in q), sum(x[1] for x in q))
                add(("res", "HT/FT fav/fav", b), F(h1) > D(h1) and F(full) > D(full), test)
        T = main_line(tot.get(eid, []))
        if T:
            ntot += 1
            S = main_line(hcp.get(eid, [])) or 0.0
            qt = [x[0] + x[1] for x in reg]
            h2t, h2ot = qt[2] + qt[3], qt[2] + qt[3] + sum(x[0] + x[1] for x in ot)
            stats = {"2H total reg": (h2t, T / 2), "2H total incl OT": (h2ot, T / 2), "highest quarter": (max(qt), T / 4),
                     "lowest quarter": (min(qt), T / 4)}
            for i in range(4):
                stats[f"Q{i + 1} total"] = (qt[i], T / 4)
            eh, ea = (T - S) / 2, (T + S) / 2
            stats["team 1H home"] = (reg[0][0] + reg[1][0], eh / 2); stats["team 1H away"] = (reg[0][1] + reg[1][1], ea / 2)
            stats["team Q1 home"] = (reg[0][0], eh / 4); stats["team Q1 away"] = (reg[0][1], ea / 4)
            for name, (x, e) in stats.items():
                if e <= 0:
                    continue
                for k in range(35, 66):
                    r = k * 0.02
                    L = round(r * e) + 0.5  # nearest .5 line
                    rb = f"{0.02 * int(L / e / 0.02 + 1e-9):.2f}"
                    add(("tot", f"{name} Over", rb), x > L, test)
                    add(("tot", f"{name} Under", rb), x < L, test)
    out, lines = {}, [f"result markets: {nres} games with moneyline; total markets: {ntot} games with a main total"]
    for kind in ("res", "tot"):
        for mk in sorted({k[1] for k in R if k[0] == kind}):
            rows = []
            for b in sorted({k[2] for k in R if k[:2] == (kind, mk)}):
                x = R[(kind, mk, b)]
                if x[0] < 100 or x[2] < 50:
                    continue
                tr, te = x[1] / x[0], x[3] / x[2]
                out[f"{kind}|{mk}|{b}"] = {"n_train": x[0], "train": tr, "n_test": x[2], "test": te}
                if min(tr, te) >= 0.78:
                    rows.append(f"    {'pf' if kind == 'res' else 'r '} {b}: TRAIN {tr:.1%} ({x[0]})  TEST {te:.1%} ({x[2]})"
                                + ("  <- TIER 1 level" if min(tr, te) >= 0.82 and x[0] >= 200 and x[2] >= 200 else ""))
            if rows:
                lines.append(f"\n== {mk}")
                lines += rows
    txt = "\n".join(lines)
    print(txt)
    open("reports/bk_markets_bt_out.txt", "w", encoding="utf-8").write(txt)
    json.dump(out, open("reports/bk_markets_calib.json", "w"), indent=1)


if __name__ == "__main__":
    main()
