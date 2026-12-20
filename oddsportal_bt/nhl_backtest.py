"""Backtest our hockey model (sports_model.py, reports/hockey_model.json) on the free NHL public API, REGULAR TIME
(SportyBet hockey totals 18/19/20 settle on regular time: OT/shootout winner's extra goal is removed).

For every game only each team's previous 10 games are used:
   mu = b0 + b1*team_for_avg + b2*opp_against_avg + b3*(team_GD_avg - opp_GD_avg)   (per side, fitted coefficients), Poisson
Every Under/Over leg with model chance >= 70% is settled from the real regular-time score.
Output: real win rate by leg kind x model band -> reports/nhl_calib.json

  python nhl_backtest.py
"""
import json, math, statistics as S, time
from collections import defaultdict, deque
from pathlib import Path
from book_favs import http

HERE = Path(__file__).parent
CACHE = HERE / "cache" / "nhl"; CACHE.mkdir(parents=True, exist_ok=True)
SEASONS = ["20212022", "20222023", "20232024", "20242025", "20252026"]
M = json.load(open(HERE / "reports" / "hockey_model.json"))


def season_games(season):
    teams = sorted({s["teamAbbrev"]["default"] for s in http("https://api-web.nhle.com/v1/standings/now")["standings"]} | {"ARI", "UTA"})
    games = {}
    for t in teams:
        f = CACHE / f"{t}_{season}.json"
        if not f.exists():
            try:
                f.write_text(json.dumps(http(f"https://api-web.nhle.com/v1/club-schedule-season/{t}/{season}")))
            except Exception:
                continue
            time.sleep(0.3)
        for g in json.loads(f.read_text()).get("games", []):
            if g.get("gameType") == 2 and g.get("gameState") in ("OFF", "FINAL") and "score" in g["homeTeam"]:
                games[g["id"]] = g
    return games


def pois_cdf(k, mu):
    return sum(math.exp(-mu) * mu ** i / math.factorial(i) for i in range(int(k) + 1))


def main():
    G = {}
    for s in SEASONS:
        G.update(season_games(s))
    games = sorted(G.values(), key=lambda g: (g["gameDate"], g["id"]))
    print(f"{len(games)} NHL regular-season games")
    hist = defaultdict(lambda: deque(maxlen=10))
    res = defaultdict(lambda: [0, 0])
    for g in games:
        h, a = g["homeTeam"]["abbrev"], g["awayTeam"]["abbrev"]
        hs, as_ = g["homeTeam"]["score"], g["awayTeam"]["score"]
        if (g.get("gameOutcome") or {}).get("lastPeriodType") in ("OT", "SO"):
            hs = as_ = min(hs, as_)  # regulation ended level
        H, A = hist[h], hist[a]
        if len(H) >= 6 and len(A) >= 6:
            f = lambda D, i: S.mean(x[i] for x in D)
            gd = lambda D: f(D, 0) - f(D, 1)
            mus = []
            for side, (T, O, key) in enumerate(((H, A, "ft/home"), (A, H, "ft/away"))):
                b = M[key]["b"]
                mus.append(max(0.05, b[0] + b[1] * f(T, 0) + b[2] * f(O, 1) + b[3] * (gd(T) - gd(O))))
            legs = []
            for side, mu in enumerate(mus):
                act = hs if side == 0 else as_
                for L in (1.5, 2.5, 3.5, 4.5):
                    legs.append(("team", L, mu, act))
            for L in (4.5, 5.5, 6.5, 7.5):
                legs.append(("match", L, mus[0] + mus[1], hs + as_))
            for kind, L, mu, act in legs:
                pu = pois_cdf(math.floor(L), mu)
                for sel, p, won in (("Under", pu, act < L), ("Over", 1 - pu, act > L)):
                    if p < 0.70: continue
                    band = "0.90+" if p >= .90 else f"{math.floor(p * 20) / 20:.2f}"
                    for k in ((f"hockey {sel}", band), (f"hockey {sel}", "ALL"), (f"hockey {kind} {sel}", band)):
                        res[k][0] += won; res[k][1] += 1
        hist[h].append((hs, as_)); hist[a].append((as_, hs))
    out = {}
    for (t, b), v in sorted(res.items()):
        out.setdefault(t, {})[b] = v
    (HERE / "reports" / "nhl_calib.json").write_text(json.dumps(out, indent=1))
    for t, B in out.items():
        for b, (w, n) in sorted(B.items(), key=lambda x: (x[0] == "ALL", x[0])):
            print(f"{t:22} {b:>6} n={n:6} won {w / n:6.1%}{'   <- Tier 1 level' if w / n >= .82 and n >= 200 and b != 'ALL' else ''}")


if __name__ == "__main__":
    main()
