"""Basketball TEAM POINTS backtest (4 seasons, OddsPortal). No team-total odds are stored, so each team's line is
rebuilt the way bookmakers set it: home line = (total - home handicap)/2, away = (total + home handicap)/2,
from the main (nearest 50/50) closing total and handicap. A team-total bet at ~1.87 needs > 53.5% to profit.
Scopes: 1 = full game, 3 = 1st half.   python bk_team_pts.py
"""
import collections, json, re, sqlite3, statistics
from pathlib import Path
HERE = Path(__file__).parent

def f2(o, u): return (1/o)/(1/o+1/u)

def main_line(L):
    best = None
    for line, close in L:
        pr = [v for v in json.loads(close or "{}").values() if isinstance(v, list) and len(v) == 2 and v[0] > 1 and v[1] > 1]
        if len(pr) < 3: continue
        f = statistics.median(f2(*v) for v in pr)
        if best is None or abs(f-.5) < abs(best[1]-.5): best = (line, f)
    return best

con = sqlite3.connect(HERE / "op_backtest.db")
G = {e: r for e, *r in con.execute("SELECT eid, league_url, season, ft_h, ft_a, partial FROM matches WHERE sport='basketball'")}
D = collections.defaultdict(list)
for eid, bt, sc, line, close in con.execute("SELECT eid, bt, scope, line, close FROM odds WHERE bt IN (2,5) AND scope IN (1,3)"):
    if eid in G: D[(eid, bt, sc)].append((line, close))
rows = []
for (eid, bt, sc), L in D.items():
    if bt != 2: continue
    t, h = main_line(L), main_line(D.get((eid, 5, sc), []))
    if not t or not h: continue
    lg, season, fh, fa, p = G[eid]
    q = [(int(a), int(b)) for a, b in re.findall(r"(\d+):(\d+)", p or "")]
    if sc == 1:
        if fh is None: continue
        hp, ap = fh, fa
    else:
        if len(q) < 4: continue
        hp, ap = q[0][0]+q[1][0], q[0][1]+q[1][1]
    m = re.findall(r"\d{4}", season or ""); s = m[-1] if m else "2027"
    hl, al = (t[0]-h[0])/2, (t[0]+h[0])/2
    fav = "home fav" if h[0] < 0 else "away fav"
    rows.append(dict(sc=sc, lg=lg.split("/")[-2], s=s, fav=fav, hl=hl, al=al, hp=hp, ap=ap, spread=abs(h[0])))

def rate(S, side, team):
    S = [r for r in S if r[team+"p"] != r[team+"l"]]
    w = sum((r[team+"p"] > r[team+"l"]) == (side == "Over") for r in S)
    return w/len(S) if S else 0, len(S)

for sc, name in ((1, "FULL GAME"), (3, "1ST HALF")):
    R = [r for r in rows if r["sc"] == sc]
    print(f"\n=== {name} team points vs rebuilt line ({len(R)} games). Need > 53.5% to profit at 1.87")
    for team, tn in (("h", "HOME"), ("a", "AWAY")):
        for side in ("Over", "Under"):
            w, n = rate(R, side, team)
            by = " ".join(f"{s[-2:]}:{rate([r for r in R if r['s']==s], side, team)[0]:.1%}" for s in sorted({r['s'] for r in R}) if s > "2023")
            print(f"  {tn} {side:<5} {w:.1%} (n={n}) | by season {by}")
    print("  -- by spread / favourite (best segments, n>=300)")
    seg = []
    for team in ("h", "a"):
        for side in ("Over", "Under"):
            for fav in ("home fav", "away fav"):
                for lo, hi in ((0, 4), (4, 8), (8, 12), (12, 99)):
                    S = [r for r in R if r["fav"] == fav and lo <= r["spread"] < hi]
                    w, n = rate(S, side, team)
                    if n >= 300:
                        ss = [rate([r for r in S if r['s'] == s], side, team)[0] for s in ("2024", "2025", "2026", "2027")]
                        seg.append((w, n, f"{'HOME' if team=='h' else 'AWAY'} {side} | {fav} spread {lo}-{hi}", ss))
    for w, n, lab, ss in sorted(seg, reverse=True)[:6]:
        print(f"  {w:.1%} n={n:5d} {lab:<38} seasons " + " ".join(f"{x:.0%}" for x in ss))
    print("  -- by league (best, n>=300)")
    seg = []
    for lg in {r["lg"] for r in R}:
        for team in ("h", "a"):
            for side in ("Over", "Under"):
                S = [r for r in R if r["lg"] == lg]; w, n = rate(S, side, team)
                if n >= 300:
                    ss = [rate([r for r in S if r['s'] == s], side, team)[0] for s in ("2024", "2025", "2026", "2027")]
                    seg.append((w, n, f"{lg} {'HOME' if team=='h' else 'AWAY'} {side}", ss))
    for w, n, lab, ss in sorted(seg, reverse=True)[:6]:
        print(f"  {w:.1%} n={n:5d} {lab:<38} seasons " + " ".join(f"{x:.0%}" for x in ss))
