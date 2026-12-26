"""MODUS Super Series darts: chance of NO 180 in a match (SportyBet market 382 '1st player to score a 180: None')
and total 180s Over/Under (market 384), from modussuperseries.com match stats (modus_collect.py).

Model, using ONLY earlier matches:
  rate_x  = player's 180s per leg played, decayed (half-life HL matches) and shrunk toward the field average (M legs)
  legs L  = match length 4..7, distribution from all earlier matches
  P(no 180) = sum_L P(L) * exp(-(rate_h + rate_a) * L)
  total 180s ~ mixture over L of Poisson((rate_h + rate_a) * L)
Test: bands of model chance vs real result, n >= 200 per band, TRAIN (older half) / TEST (newer half).
No SportyBet MODUS prices are archived yet (MODUS resumes in January), so value CANNOT be tested here; the script
prints the fair price the model implies for each band so slip prices can be compared once archived.
    python modus_180_model.py [--hl=60] [--m=40] [--min-n=10]
"""
import collections, json, math, sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).parent
SRC = HERE.parent / "tracking" / "darts" / "modus" / "matches.jsonl"
arg = lambda k, d: next((type(d)(a.split("=", 1)[1]) for a in sys.argv if a.startswith(f"--{k}=")), d)
HL = arg("hl", 60.0)       # half-life in matches
M = arg("m", 40.0)         # prior strength in legs
MIN_N = arg("min-n", 10)   # earlier matches each player needs


def load():
    rs = []
    for l in open(SRC, encoding="utf-8"):
        r = json.loads(l)
        try:
            r["ts"] = datetime.strptime(r["when"], "%d %b %Y / %H:%M").timestamp()
            r["legs"] = int(r["hs"]) + int(r["as"])
            r["s180_h"] = int(r["s180_h"]); r["s180_a"] = int(r["s180_a"])
        except (ValueError, KeyError, TypeError):
            continue
        if 4 <= r["legs"] <= 7 and max(r["hs"], r["as"]) == 4:
            rs.append(r)
    rs.sort(key=lambda r: (r["ts"], r["id"]))
    return rs


def pois_cdf(k, lam):
    return sum(math.exp(-lam) * lam ** i / math.factorial(i) for i in range(k + 1))


def run(rs):
    dec = 0.5 ** (1 / HL)
    s180 = collections.defaultdict(float); legs = collections.defaultdict(float); n = collections.Counter()
    tot180 = tot_legs = 0.0
    Lc = collections.Counter()
    out = []
    for r in rs:
        h, a = r["home"], r["away"]
        if tot_legs > 500 and n[h] >= MIN_N and n[a] >= MIN_N and sum(Lc.values()) > 200:
            mu = tot180 / tot_legs / 2                      # per player per leg
            rh = (s180[h] + M * mu) / (legs[h] + M)
            ra = (s180[a] + M * mu) / (legs[a] + M)
            lam = rh + ra
            nL = sum(Lc.values())
            pL = {L: Lc[L] / nL for L in range(4, 8)}
            p0 = sum(pL[L] * math.exp(-lam * L) for L in pL)
            over = {x: 1 - sum(pL[L] * pois_cdf(int(x), lam * L) for L in pL) for x in (0.5, 1.5, 2.5, 3.5, 4.5)}
            out.append({"ts": r["ts"], "p0": p0, "over": over, "tot": r["s180_h"] + r["s180_a"], "lam": lam,
                        "series": r["series"]})
        # update after the match
        for x, k in ((h, "s180_h"), (a, "s180_a")):
            s180[x] = s180[x] * dec + r[k]; legs[x] = legs[x] * dec + r["legs"]; n[x] += 1
        tot180 += r["s180_h"] + r["s180_a"]; tot_legs += r["legs"]
        Lc[r["legs"]] += 1
    return out


def bands(name, rows, pkey, won, width=0.05):
    cut = sorted(r["ts"] for r in rows)[len(rows) // 2]
    B = collections.defaultdict(list)
    for r in rows:
        B[int(pkey(r) / width + 1e-9)].append(r)
    print(f"-- {name}")
    worst = 0
    for b in sorted(B):
        R = B[b]; nn = len(R)
        if nn < 200:
            print(f"   model {b * width:.2f}-{(b + 1) * width:.2f}: n={nn:5d}  NOT ENOUGH DATA (<200)")
            continue
        mp = sum(pkey(r) for r in R) / nn; w = sum(won(r) for r in R) / nn
        se = (w * (1 - w) / nn) ** .5
        tr = [r for r in R if r["ts"] < cut]; te = [r for r in R if r["ts"] >= cut]
        f = lambda X: f"{sum(won(r) for r in X) / len(X):.1%}({len(X)})" if X else "-"
        worst = max(worst, abs(w - mp))
        print(f"   model {b * width:.2f}-{(b + 1) * width:.2f}: n={nn:5d} model {mp:6.1%} real {w:6.1%} +-{2 * se:4.1%}"
              f"  fair price {1 / w if w else 0:5.2f}  TRAIN {f(tr)} TEST {f(te)}")
    print(f"   largest model-vs-real gap: {100 * worst:.1f} points")


def main():
    rs = load()
    print(f"{len(rs)} MODUS matches {datetime.fromtimestamp(rs[0]['ts']):%d %b %Y} - {datetime.fromtimestamp(rs[-1]['ts']):%d %b %Y}")
    none = sum(r["s180_h"] + r["s180_a"] == 0 for r in rs)
    print(f"no 180 in the match: {none / len(rs):.1%} of all matches")
    for L in range(4, 8):
        R = [r for r in rs if r["legs"] == L]
        print(f"   {L} legs: n={len(R):5d}  no 180 {sum(r['s180_h'] + r['s180_a'] == 0 for r in R) / len(R):.1%}")
    out = run(rs)
    print(f"\nrated matches (both players >= {MIN_N} earlier matches): {len(out)}   (HL={HL}, M={M})")
    print("\n=== NO 180 in the match (market 382 'None')")
    bands("P(no 180)", out, lambda r: r["p0"], lambda r: r["tot"] == 0)
    for x in (0.5, 1.5, 2.5, 3.5, 4.5):
        print(f"\n=== total 180s UNDER {x}")
        bands(f"Under {x}", out, lambda r, x=x: 1 - r["over"][x], lambda r, x=x: r["tot"] < x, width=0.1)
    # log loss vs constant base rate
    base = sum(r["tot"] == 0 for r in out) / len(out)
    ll = lambda f: -sum(math.log(f(r) if r["tot"] == 0 else 1 - f(r)) for r in out) / len(out)
    print(f"\nlog loss no-180: model {ll(lambda r: r['p0']):.4f}  vs  one base rate {ll(lambda r: base):.4f} (lower = better)")


if __name__ == "__main__":
    main()
