"""Backtest our football stat-line model on football-data.co.uk (22 leagues x 7 seasons, ~53k matches, free).

For every match, ONLY the two teams' previous 10 league matches are used (same method as fb_stats_picks.py):
   team line mu = (team's average FOR + opponent's average AGAINST) / 2
   goals: Poisson(mu);  corners / cards: normal, sd = max(spread in those matches, sqrt(mu))
Every candidate leg (team goals, 1st-half goals, corners, cards) is scored by the model, then settled from the real result.
Output: per leg type and model-chance band, how often it REALLY won  ->  reports/fd_calib.json (used for tiering).

  python fd_backtest.py
"""
import csv, glob, io, json, math, statistics as S
from collections import defaultdict, deque
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).parent
FD = HERE.parent / "tracking" / "fdata"
N = 10


def rows():
    out = []
    for f in glob.glob(str(FD / "*.csv")):
        div = Path(f).stem.split("_")[0]
        t = open(f, encoding="latin-1").read().replace("\r\n", "\n").replace("\r", "\n")
        for r in csv.DictReader(io.StringIO(t)):
            if not r.get("HomeTeam") or not r.get("FTHG"):
                continue
            try:
                d = datetime.strptime(r["Date"], "%d/%m/%Y" if len(r["Date"]) == 10 else "%d/%m/%y")
            except ValueError:
                continue
            out.append((div, d, r))
    return sorted(out, key=lambda x: (x[0], x[1]))


def num(r, k):
    try:
        return float(r[k])
    except (KeyError, ValueError, TypeError):
        return None


def pois_cdf(k, mu):  # P(X <= k)
    return sum(math.exp(-mu) * mu ** i / math.factorial(i) for i in range(int(k) + 1))


def ncdf(x, mu, sd):
    return 0.5 * (1 + math.erf((x - mu) / (sd * math.sqrt(2))))


STATS = {  # name: (home col, away col, distribution)
    "goals": ("FTHG", "FTAG", "pois"), "1H goals": ("HTHG", "HTAG", "pois"),
    "corner": ("HC", "AC", "norm"), "booking": (None, None, "norm"),
}
LINES = {"goals": [0.5, 1.5, 2.5, 3.5], "1H goals": [0.5, 1.5], "corner": [1.5, 2.5, 3.5, 4.5, 5.5, 6.5, 7.5, 8.5, 9.5], "booking": [0.5, 1.5, 2.5, 3.5]}


def val(r, stat, side):
    if stat == "booking":
        y, rd = num(r, "HY" if side == 0 else "AY"), num(r, "HR" if side == 0 else "AR")
        return None if y is None else y + (rd or 0)
    v = num(r, STATS[stat][side])
    return v


def main():
    hist = defaultdict(lambda: deque(maxlen=N))  # (div, team) -> deque of {stat: (for, against)}
    res = defaultdict(lambda: [0, 0])            # (type, band) -> [won, n]
    for div, d, r in rows():
        h, a = r["HomeTeam"], r["AwayTeam"]
        H, A = hist[(div, h)], hist[(div, a)]
        if len(H) >= 6 and len(A) >= 6:
            for stat, (_, _, dist) in STATS.items():
                for side, (T, O) in enumerate(((H, A), (A, H))):
                    tf = [x[stat][0] for x in T if x.get(stat) and x[stat][0] is not None]
                    oa = [x[stat][1] for x in O if x.get(stat) and x[stat][1] is not None]
                    actual = val(r, stat, side)
                    if len(tf) < 6 or len(oa) < 6 or actual is None:
                        continue
                    mu = (S.mean(tf) + S.mean(oa)) / 2
                    sd = max(S.pstdev(tf + oa), math.sqrt(max(mu, 0.1)))
                    for L in LINES[stat]:
                        p_under = pois_cdf(math.floor(L), mu) if dist == "pois" else ncdf(L, mu, sd)
                        for sel, p, won in (("Under", p_under, actual < L), ("Over", 1 - p_under, actual > L)):
                            if p < 0.70:
                                continue
                            band = "0.90+" if p >= .90 else f"{math.floor(p * 20) / 20:.2f}"
                            name = f"football {'1H ' if stat == '1H goals' else ''}{'team goals' if 'goals' in stat else stat} {sel}"
                            for k in ((name, band), (name, "ALL")):
                                res[k][0] += won; res[k][1] += 1
            # 1st-half MATCH goals Over 0.5 (our 13/14 Tier 1 type)
            fh = [x["1H goals"][0] for x in H if x.get("1H goals") and x["1H goals"][0] is not None]
            fa = [x["1H goals"][1] for x in H if x.get("1H goals") and x["1H goals"][1] is not None]
            gh = [x["1H goals"][0] for x in A if x.get("1H goals") and x["1H goals"][0] is not None]
            ga = [x["1H goals"][1] for x in A if x.get("1H goals") and x["1H goals"][1] is not None]
            hg, ag = num(r, "HTHG"), num(r, "HTAG")
            if min(len(fh), len(gh)) >= 6 and hg is not None:
                mu = (S.mean(fh) + S.mean(ga)) / 2 + (S.mean(gh) + S.mean(fa)) / 2
                p = 1 - math.exp(-mu)
                if p >= 0.70:
                    band = "0.90+" if p >= .90 else f"{math.floor(p * 20) / 20:.2f}"
                    for k in (("football 1H match goals Over", band), ("football 1H match goals Over", "ALL")):
                        res[k][0] += (hg + ag) > 0; res[k][1] += 1
        for side, team in ((0, h), (1, a)):
            entry = {}
            for stat in STATS:
                f, o = val(r, stat, side), val(r, stat, 1 - side)
                entry[stat] = (f, o) if f is not None and o is not None else None
            hist[(div, team)].append(entry)
    out = {}
    for (t, b), (w, n) in sorted(res.items()):
        out.setdefault(t, {})[b] = [w, n]
    (HERE / "reports" / "fd_calib.json").write_text(json.dumps(out, indent=1))
    print(f"{'leg type':32} {'model band':>10} {'n':>7} {'won':>7}")
    for t, B in out.items():
        for b, (w, n) in sorted(B.items(), key=lambda x: (x[0] == "ALL", x[0])):
            print(f"{t:32} {b:>10} {n:7} {w / n:7.1%}{'   <- Tier 1 level' if w / n >= .82 and n >= 200 and b != 'ALL' else ''}")


if __name__ == "__main__":
    main()
