"""Tennis out-of-sample backtest on tennis-data.co.uk (ATP + WTA tour, 2016-2026, free).

A) Favourites: fair chance = de-vigged Pinnacle closing price (avg of books if no Pinnacle).
   Does the favourite win more often than the price says?  Paid at the AVERAGE price (SportyBet-like).
   Train = 2016-2022, TEST = 2023-2026 (never used to pick the rule).
B) Our total-games model (same features as tennis_model.py: each player's last 15 best-of-3 matches,
   avg games won / lost / total / difference), fitted on 2016-2022 only, then on 2023-2026:
   when the model says 80% for an Over/Under line, how often did it really happen?

  python tennis_backtest.py          -> prints + writes reports/tennis_calib.json
"""
import bisect, collections, datetime as dt, json, statistics, sys
from pathlib import Path

import numpy as np
import openpyxl

HERE = Path(__file__).parent
DATA = HERE.parent / "tracking" / "tdata"
TEST_FROM = dt.datetime(2023, 1, 1)
LINES = {"tot": [18.5, 19.5, 20.5, 21.5, 22.5, 23.5, 24.5], "home": [8.5, 9.5, 10.5, 11.5, 12.5, 13.5],
         "away": [8.5, 9.5, 10.5, 11.5, 12.5, 13.5]}
BANDS = [(0.70, 0.75), (0.75, 0.80), (0.80, 0.85), (0.85, 0.90), (0.90, 1.01)]


def num(v):
    try:
        f = float(v)
        return f if f > 1 else None
    except (TypeError, ValueError):
        return None


def load():
    out = []
    for f in sorted(DATA.glob("*.xlsx")):
        tour = f.name[:3].upper()
        ws = openpyxl.load_workbook(f, read_only=True).active
        it = ws.iter_rows(values_only=True)
        hdr = list(next(it))
        ix = {h: i for i, h in enumerate(hdr) if h}
        for r in it:
            g = lambda k: r[ix[k]] if k in ix and ix[k] < len(r) else None
            d = g("Date")
            if not isinstance(d, dt.datetime) or not g("Winner"):
                continue
            sets = []
            for s in range(1, 6):
                a, b = g(f"W{s}"), g(f"L{s}")
                if isinstance(a, (int, float)) and isinstance(b, (int, float)):
                    sets.append((int(a), int(b)))
            out.append({"tour": tour, "date": d, "w": g("Winner"), "l": g("Loser"), "bo": g("Best of"),
                        "done": (g("Comment") or "") == "Completed", "sets": sets, "lvl": g("Series") or g("Tier"),
                        "psw": num(g("PSW")), "psl": num(g("PSL")), "avw": num(g("AvgW")), "avl": num(g("AvgL")),
                        "mxw": num(g("MaxW")), "mxl": num(g("MaxL"))})
    import csv, re
    for f in sorted((DATA / "tml").glob("*_challenger.csv")):
        for r in csv.DictReader(open(f, encoding="utf-8", errors="ignore")):
            sc = r.get("score") or ""
            sets = [(int(a), int(b)) for a, b in re.findall(r"(\d+)-(\d+)(?:\(\d+\))?", sc)]
            try:
                d = dt.datetime.strptime(r["tourney_date"], "%Y%m%d") + dt.timedelta(days=int(r.get("match_num") or 0) % 7)
            except Exception:
                continue
            done = bool(sets) and not re.search(r"RET|W/O|DEF|ABD|unfinished", sc, re.I)
            out.append({"tour": "CH", "date": d, "w": r["winner_name"], "l": r["loser_name"], "bo": int(r.get("best_of") or 3),
                        "done": done, "sets": sets, "lvl": "Challenger", "psw": None, "psl": None, "avw": None,
                        "avl": None, "mxw": None, "mxl": None})
    out.sort(key=lambda m: m["date"])
    return out


def fair(a, b):
    x, y = 1 / a, 1 / b
    return x / (x + y)


def test_favourites(M):
    print("=== A) FAVOURITES vs closing price (fair = de-vigged Pinnacle), paid at AVERAGE price\n")
    res = {}
    for tour in ("ATP", "WTA"):
        for lo, hi in ((0.60, 0.70), (0.70, 0.78), (0.78, 0.86), (0.86, 0.93), (0.93, 1.0)):
            for part in ("train", "TEST"):
                n = w = 0; exp = roi = 0.0
                for m in M:
                    if m["tour"] != tour or not m["done"] or (part == "TEST") != (m["date"] >= TEST_FROM):
                        continue
                    a, b = (m["psw"], m["psl"]) if m["psw"] and m["psl"] else (m["avw"], m["avl"])
                    if not a or not b or not m["avw"] or not m["avl"]:
                        continue
                    pw = fair(a, b)
                    for p, won, price in ((pw, True, m["avw"]), (1 - pw, False, m["avl"])):
                        if lo <= p < hi:
                            n += 1; w += won; exp += p; roi += (price - 1) if won else -1
                if n >= 30:
                    print(f"  {tour} fav fair {lo:.0%}-{hi:.0%} {part:<5} n={n:5d} won {w / n:5.1%} vs price {exp / n:5.1%}  ROI {roi / n:+5.1%}")
                    res[f"{tour} {lo:.2f} {part}"] = [n, w / n, exp / n, roi / n]
        print()
    return res


def test_model(M, only=None):
    print(f"=== B) OUR TOTAL-GAMES MODEL: fit 2016-2022, judged on 2023-2026  [{only or 'all tours'}]\n")
    hist = collections.defaultdict(list)  # player -> [(date, won, lost)]
    rows = []
    for m in M:
        if m["bo"] != 3 or not m["done"] or len(m["sets"]) < 2:
            continue
        gw = sum(a for a, b in m["sets"]); gl = sum(b for a, b in m["sets"])
        fa, fb = feats(hist[m["w"]]), feats(hist[m["l"]])
        if fa and fb and (only is None or m["tour"] in only):
            # randomise who is 'home' so the winner isn't always first
            if hash((m["w"], m["date"])) % 2:
                rows.append((m, X_for(fa, fb), {"home": gw, "away": gl, "tot": gw + gl}))
            else:
                rows.append((m, X_for(fb, fa), {"home": gl, "away": gw, "tot": gw + gl}))
        hist[m["w"]].append((gw, gl)); hist[m["l"]].append((gl, gw))
    tr = [r for r in rows if r[0]["date"] < TEST_FROM]; te = [r for r in rows if r[0]["date"] >= TEST_FROM]
    print(f"  {len(rows)} matches with both players' history ({len(tr)} train / {len(te)} test)\n")
    cal = {}
    for k in ("tot", "home", "away"):
        X = np.array([r[1][k] for r in tr]); y = np.array([r[2][k] for r in tr])
        b, *_ = np.linalg.lstsq(X, y, rcond=None)
        res = sorted(float(v) for v in y - X @ b)
        for side in ("over", "under"):
            C = collections.defaultdict(lambda: [0, 0, 0.0])
            for r in te:
                mu = sum(c * x for c, x in zip(b, r[1][k]))
                for L in LINES[k]:
                    po = 1 - bisect.bisect_right(res, L - mu) / len(res)
                    p, won = (po, r[2][k] > L) if side == "over" else (1 - po, r[2][k] < L)
                    for lo, hi in BANDS:
                        if lo <= p < hi:
                            c = C[lo]; c[0] += 1; c[1] += won; c[2] += p
            parts = []
            for lo, hi in BANDS:
                n, w, ps = C[lo]
                if n >= 50:
                    parts.append(f"said {ps / n:.0%} -> {w / n:.1%} (n={n})")
                    cal[f"{k} {side} {lo:.2f}"] = [n, w / n, ps / n]
            name = {"tot": "match games", "home": "player games", "away": "player games"}[k]
            if k != "away":
                print(f"  {name:<12} {side:<5} " + " | ".join(parts))
    return cal


def feats(R):
    R = R[-15:]
    if len(R) < 6:
        return None
    gw = statistics.mean(r[0] for r in R); gl = statistics.mean(r[1] for r in R)
    return gw, gl, gw + gl, gw - gl


def X_for(fa, fb):
    return {"home": [1, fa[0], fb[1], fa[3] - fb[3]], "away": [1, fb[0], fa[1], fb[3] - fa[3]],
            "tot": [1, fa[2], fb[2], abs(fa[3] - fb[3])]}


def main():
    M = load()
    print(f"{len(M)} matches {M[0]['date']:%Y-%m-%d} .. {M[-1]['date']:%Y-%m-%d}\n")
    out = {"favourites": test_favourites(M), "model": test_model(M), "model_tour": test_model(M, ("ATP", "WTA")),
           "model_challenger": test_model(M, ("CH",))}
    (HERE / "reports" / "tennis_calib.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
