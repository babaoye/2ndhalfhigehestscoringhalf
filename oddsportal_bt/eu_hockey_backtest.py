"""Our hockey model on EUROPEAN (and AHL/NHL) leagues from OddsPortal, REGULAR TIME (= sum of the 3 periods,
which is how SportyBet settles hockey totals).

Same model as nhl_backtest.py / sports_model.py (reports/hockey_model.json): each team's previous 10 games
IN THE SAME LEAGUE, mu = b0 + b1*for + b2*opp_against + b3*(GD diff), Poisson.
A) Calibration: when the model says 80% for an Under/Over, how often did it really win? (all leagues, by league,
   older seasons vs the newest two)
B) Favourites in the regular-time 1X2 (closing prices in the OddsPortal archive): win rate vs fair chance.

  python eu_hockey_backtest.py     -> reports/euhockey_calib.json
"""
import collections, json, math, re, sqlite3, statistics as S
from pathlib import Path

HERE = Path(__file__).parent
M = json.load(open(HERE / "reports" / "hockey_model.json"))


def pois_cdf(k, mu):
    return sum(math.exp(-mu) * mu ** i / math.factorial(i) for i in range(int(k) + 1))


def reg_score(partial):
    q = [(int(a), int(b)) for a, b in re.findall(r"(\d+):(\d+)", partial or "")]
    if len(q) < 3:
        return None
    return sum(a for a, b in q[:3]), sum(b for a, b in q[:3])


def band(p):
    return "0.90+" if p >= .90 else f"{math.floor(p * 20) / 20:.2f}"


def main():
    con = sqlite3.connect(f"file:{(HERE / 'op_backtest.db').as_posix()}?mode=ro", uri=True, timeout=120)
    rows = con.execute("SELECT eid, league_url, ts, home, away, partial FROM matches WHERE sport='hockey' ORDER BY ts").fetchall()
    odds = {e: json.loads(c) for e, c in con.execute(
        "SELECT o.eid, o.close FROM odds o JOIN matches m USING(eid) WHERE m.sport='hockey' AND o.bt=1 AND o.scope=2")}
    years = sorted({__import__("datetime").datetime.utcfromtimestamp(r[2]).year for r in rows if r[2]})
    test_from = __import__("datetime").datetime(years[-1] - 1, 7, 1).timestamp() if years else 0
    print(f"{len(rows)} games, {len({r[1] for r in rows})} leagues; TEST = games after {years[-1] - 1}-07-01\n")

    hist = collections.defaultdict(lambda: collections.deque(maxlen=10))
    res = collections.defaultdict(lambda: [0, 0])
    fav = collections.defaultdict(lambda: [0, 0, 0.0, 0.0])
    for eid, lg, ts, h, a, partial in rows:
        sc = reg_score(partial)
        if not sc or not ts:
            continue
        hs, as_ = sc
        part = "TEST" if ts >= test_from else "train"
        lgn = (lg or "").strip("/").split("/", 1)[-1]
        H, A = hist[(lg, h)], hist[(lg, a)]
        if len(H) >= 6 and len(A) >= 6:
            f = lambda D, i: S.mean(x[i] for x in D)
            gd = lambda D: f(D, 0) - f(D, 1)
            mus = []
            for T, O, key in ((H, A, "ft/home"), (A, H, "ft/away")):
                b = M[key]["b"]
                mus.append(max(0.05, b[0] + b[1] * f(T, 0) + b[2] * f(O, 1) + b[3] * (gd(T) - gd(O))))
            legs = [("team", L, mu, hs if i == 0 else as_) for i, mu in enumerate(mus) for L in (1.5, 2.5, 3.5, 4.5)]
            legs += [("match", L, mus[0] + mus[1], hs + as_) for L in (4.5, 5.5, 6.5, 7.5)]
            for kind, L, mu, act in legs:
                pu = pois_cdf(math.floor(L), mu)
                for sel, p, won in (("Under", pu, act < L), ("Over", 1 - pu, act > L)):
                    if p < 0.70:
                        continue
                    for k in ((f"hockey {kind} {sel}", band(p)), (f"hockey {kind} {sel} {part}", band(p)),
                              (f"hockey {sel}", band(p)), (f"{lgn} | {kind} {sel}", "0.80+" if p >= .8 else "0.70")):
                        res[k][0] += won; res[k][1] += 1
        # favourites, regular-time 1X2 (home / draw / away)
        bk = odds.get(eid) or {}
        P = [v for v in bk.values() if len(v) == 3 and all(v)]
        if len(P) >= 2:
            fair = [S.mean((1 / p[i]) / sum(1 / x for x in p) for p in P) for i in range(3)]
            avg = [S.mean(p[i] for p in P) for i in range(3)]
            for i, won in ((0, hs > as_), (2, as_ > hs)):
                if fair[i] >= 0.55:
                    lo = 0.70 if fair[i] >= 0.70 else (0.62 if fair[i] >= 0.62 else 0.55)
                    c = fav[(lo, part)]; c[0] += 1; c[1] += won; c[2] += fair[i]; c[3] += (avg[i] - 1) if won else -1
        hist[(lg, h)].append((hs, as_)); hist[(lg, a)].append((as_, hs))

    out = {}
    for (t, b), v in sorted(res.items()):
        out.setdefault(t, {})[b] = v
    print("=== A) MODEL CALIBRATION (regular time)")
    for t, B in out.items():
        if "|" in t or t.startswith("hockey Under") or t.startswith("hockey Over"):
            continue
        line = "  ".join(f"{b}: {w / n:5.1%} (n={n})" for b, (w, n) in sorted(B.items()) if n >= 50)
        if line:
            print(f"  {t:30} {line}")
    print("\n=== by league (model said 80%+)")
    for t, B in sorted(out.items()):
        if "|" in t and "0.80+" in B and B["0.80+"][1] >= 60:
            w, n = B["0.80+"]
            print(f"  {t:60} n={n:5} won {w / n:5.1%}{'  <- below 80%' if w / n < .80 else ''}")
    print("\n=== B) FAVOURITE TO WIN IN REGULAR TIME vs fair price (paid at average price)")
    for (lo, part), (n, w, e, r) in sorted(fav.items()):
        print(f"  fair >= {lo:.0%}  {part:<5} n={n:5} won {w / n:5.1%} vs fair {e / n:5.1%}  ROI {r / n:+5.1%}")
    out["_fav"] = {f"{lo} {part}": v for (lo, part), v in fav.items()}
    (HERE / "reports" / "euhockey_calib.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
