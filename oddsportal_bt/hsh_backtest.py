"""Highest Scoring Half backtest (SportyBet market 52: 1st half / 2nd half / Equal;
53 = home team's highest scoring half, 54 = away team's).

Uses half-time scores + closing 1X2 (and O/U 2.5 where we have it) from op_backtest.db.
Rules are found on the OLD seasons (train) and checked on 2025/2026 + 2026/2027 (test).

  python hsh_backtest.py                 # writes reports/hsh_games.csv + prints the tables
"""
import collections, csv, json, re, sqlite3
from pathlib import Path

from backtest import consensus

HERE = Path(__file__).parent
TEST = {"2025/2026", "2026/2027"}


def load():
    con = sqlite3.connect(HERE / "op_backtest.db")
    ou = {}
    for eid, line, close in con.execute("SELECT eid, line, close FROM odds WHERE bt=2 AND scope=2 AND line=2.5"):
        c = consensus(json.loads(close or "{}"), 2)
        if c and c[3] >= 3:
            ou[eid] = c[2][0]  # P(over 2.5)
    x12 = {}
    for eid, close in con.execute("SELECT eid, close FROM odds WHERE bt=1 AND scope=2"):
        c = consensus(json.loads(close or "{}"), 3)
        if c and c[3] >= 3:
            x12[eid] = c[2]
    rows = []
    for eid, lg, season, p in con.execute("SELECT eid, league_url, season, partial FROM matches WHERE sport='football'"):
        m = re.findall(r"(\d+):(\d+)", p or "")
        if len(m) < 2 or eid not in x12:
            continue
        (h1, a1), (h2, a2) = [(int(a), int(b)) for a, b in m[:2]]
        ph, pd, pa = x12[eid]
        rows.append({
            "eid": eid, "league": lg, "test": season in TEST,
            "ph": ph, "pd": pd, "pa": pa, "pover": ou.get(eid),
            "g1": h1 + a1, "g2": h2 + a2, "h1": h1, "h2": h2, "a1": a1, "a2": a2,
        })
    return rows


def res(r, kind):
    if kind == "match":
        return r["g2"] > r["g1"]
    if kind == "home":
        return r["h2"] > r["h1"]
    return r["a2"] > r["a1"]


def table(rows, key, kind, price, min_n=300):
    """key(row) -> bucket label; prints train/test 2H rate and ROI at the given SportyBet price."""
    b = collections.defaultdict(lambda: [[0, 0], [0, 0]])  # bucket -> [train(n,win), test(n,win)]
    for r in rows:
        k = key(r)
        if k is None:
            continue
        s = b[k][1 if r["test"] else 0]
        s[0] += 1
        s[1] += res(r, kind)
    out = []
    for k, ((n0, w0), (n1, w1)) in sorted(b.items(), key=lambda kv: str(kv[0])):
        if n0 + n1 < min_n:
            continue
        out.append((k, n0, w0 / n0 if n0 else 0, n1, w1 / n1 if n1 else 0))
    print(f"\n== {kind} 2nd half | by {key.__name__} | ROI at {price} (break-even {1/price:.1%})")
    print(f"{'bucket':>28} {'train n':>8} {'rate':>6} {'ROI':>7} | {'test n':>7} {'rate':>6} {'ROI':>7}")
    for k, n0, r0, n1, r1 in out:
        print(f"{str(k):>28} {n0:8d} {r0:6.1%} {r0*price-1:+7.1%} | {n1:7d} {r1:6.1%} {r1*price-1:+7.1%}")
    return out


def fav(r):
    p = max(r["ph"], r["pa"])
    return f"fav {int(p*20)*5}-{int(p*20)*5+5}%"


def draw(r):
    return f"draw {int(r['pd']*50)*2}-{int(r['pd']*50)*2+2}%"


def over25(r):
    return None if r["pover"] is None else f"O2.5 {int(r['pover']*10)*10}-{int(r['pover']*10)*10+10}%"


def home_side(r):
    p = r["ph"]
    return f"home {int(p*10)*10}-{int(p*10)*10+10}%"


def away_side(r):
    p = r["pa"]
    return f"away {int(p*10)*10}-{int(p*10)*10+10}%"


if __name__ == "__main__":
    rows = load()
    print(f"{len(rows)} games ({sum(r['test'] for r in rows)} in the test seasons)")
    with open(HERE / "reports" / "hsh_games.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    table(rows, lambda r: "ALL", "match", 2.15)
    table(rows, fav, "match", 2.15)
    table(rows, draw, "match", 2.15)
    table(rows, over25, "match", 2.15)
    table(rows, home_side, "home", 2.60)
    table(rows, away_side, "away", 2.70)
