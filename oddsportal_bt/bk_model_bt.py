"""Team-points model vs every bookmaker line (alt lines too), 4 seasons of OddsPortal basketball.

Model for a game: expected points in a period = (home's avg scored + away's avg allowed)/2 + (away scored + home allowed)/2
over each team's last N games in the same league (before kick-off), sd = pooled sd of those team totals.
P(over L) = 1 - Phi((L - mu)/sd).  Compare to the consensus fair chance at that SAME line.
Rule family (the Nov rule): Over only, book fair >= 65%, model 5-15 pts above book.  Paid at average price.

  python bk_model_bt.py
"""
import collections, json, math, re, sqlite3, statistics
from pathlib import Path

from bk_totals_bt import season_key, fair2

HERE = Path(__file__).parent
N = 12


def per(scope, fh, fa, p):
    q = [(int(a), int(b)) for a, b in re.findall(r"(\d+):(\d+)", p or "")]
    if len(q) < 4:
        return None
    if scope == 1:
        return (fh, fa) if fh is not None else None
    if scope == 3:
        return (q[0][0] + q[1][0], q[0][1] + q[1][1])
    return q[0]


def Phi(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def main():
    con = sqlite3.connect(HERE / "op_backtest.db")
    games = list(con.execute("SELECT eid, league_url, season, ts, home, away, ft_h, ft_a, partial FROM matches WHERE sport='basketball' ORDER BY ts"))
    odds = collections.defaultdict(list)
    for eid, scope, line, close in con.execute("SELECT eid, scope, line, close FROM odds WHERE bt=2 AND scope IN (1,3,8)"):
        odds[(eid, scope)].append((line, json.loads(close or "{}")))
    hist = collections.defaultdict(lambda: collections.deque(maxlen=N))  # (league, team, scope) -> (scored, allowed)
    bets = []
    for eid, lg, season, ts, h, a, fh, fa, p in games:
        for scope in (1, 3, 8):
            s = per(scope, fh, fa, p)
            if s is None:
                continue
            H, A = hist[(lg, h, scope)], hist[(lg, a, scope)]
            if len(H) >= 8 and len(A) >= 8 and (eid, scope) in odds:
                hs = statistics.mean(x for x, _ in H); ha = statistics.mean(y for _, y in H)
                as_ = statistics.mean(x for x, _ in A); aa = statistics.mean(y for _, y in A)
                mu = (hs + aa) / 2 + (as_ + ha) / 2
                sd = statistics.pstdev([x + y for x, y in H] + [x + y for x, y in A])
                sd = max(sd, {1: 12, 3: 8, 8: 5}[scope])
                tot = s[0] + s[1]
                for line, close in odds[(eid, scope)]:
                    cl = [v for v in close.values() if isinstance(v, list) and len(v) == 2 and v[0] > 1 and v[1] > 1]
                    if len(cl) < 3 or tot == line:
                        continue
                    f = statistics.median(fair2(*v) for v in cl)
                    pm = 1 - Phi((line - mu) / sd)
                    for side, pb, pmod, price, won in (("Over", f, pm, statistics.mean(v[0] for v in cl), tot > line),
                                                      ("Under", 1 - f, 1 - pm, statistics.mean(v[1] for v in cl), tot < line)):
                        if pb >= 0.55 and pmod - pb >= 0.03:
                            bets.append((scope, side, pb, pmod - pb, price, won, season_key(season) >= 2026, lg))
        for scope in (1, 3, 8):
            s = per(scope, fh, fa, p)
            if s:
                hist[(lg, h, scope)].append((s[0], s[1])); hist[(lg, a, scope)].append((s[1], s[0]))
    out = []
    SC = {1: "full game", 3: "1st half", 8: "1st quarter"}
    for scope in (1, 3, 8):
        for side in ("Over", "Under"):
            for blo, bhi in ((0.55, 0.65), (0.65, 0.75), (0.75, 0.9)):
                for elo, ehi in ((0.03, 0.05), (0.05, 0.10), (0.10, 0.15), (0.15, 1)):
                    r = []
                    for t in (False, True):
                        S = [b for b in bets if b[0] == scope and b[1] == side and blo <= b[2] < bhi and elo <= b[3] < ehi and b[6] == t]
                        if not S:
                            r.append(None); continue
                        r.append((len(S), sum(b[5] for b in S) / len(S), sum(b[2] for b in S) / len(S),
                                  sum((b[4] - 1) if b[5] else -1 for b in S) / len(S)))
                    if None in r or r[0][0] < 50:
                        continue
                    flag = "  <== holds" if r[0][3] > 0 and r[1][3] > 0 else ""
                    out.append(f"{SC[scope]:<11} {side:<5} book {blo:.0%}-{bhi:.0%} model +{elo:.0%}..{ehi if ehi < 1 else 'up'} | "
                               f"train n={r[0][0]:6d} won {r[0][1]:.1%} (book said {r[0][2]:.1%}) ROI {r[0][3]:+.1%} | "
                               f"TEST n={r[1][0]:6d} won {r[1][1]:.1%} (book {r[1][2]:.1%}) ROI {r[1][3]:+.1%}{flag}")
    txt = "\n".join(out)
    print(txt)
    (HERE / "reports" / "bk_model_bt.txt").write_text(txt, encoding="utf-8")


if __name__ == "__main__":
    main()
