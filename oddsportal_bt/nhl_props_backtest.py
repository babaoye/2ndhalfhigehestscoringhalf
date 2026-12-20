"""NHL player props backtest (SportyBet 777 shots on goal X+, 768 points X+, 770 assists X+, 719 goalie saves X+;
all incl. overtime, one-sided "X or more" ladders).

Data: tracking/nhl/nhl_boxscores.db (NHL API box scores; collect_nhl_boxscores.py).
VERIFIED 2026-12-20:
  - Box-score SOG include overtime and exclude the shootout (6 OT games checked shot by shot against the NHL
    play-by-play; skater sums == team SOG in 651/652 OT/SO team-games). Matches SportyBet's "incl. overtime".
  - SportyBet sports rules, Ice Hockey > Player Markets: "If a goalie does not start the game, the bet will be voided."
    -> the backtest uses the goalie who actually started (most ice time); a pulled starter counts as a real result.
NOT VERIFIED: SportyBet's ice hockey rules say nothing about SKATERS who do not play (football/basketball: void).
  Only players who played appear in the box scores, so this test assumes void; book skater props only after
  NHL line-ups are confirmed.

Models (all inputs strictly from games BEFORE the one predicted):
  skater rate  lam = 0.5 * mean(last 10) + 0.5 * mean(last 40)        (>= 10 prior games)
  shots also x opponent factor = (opponent's shots allowed / game, last 20) / league average, ^0.5
  count model  Poisson, or negative binomial with dispersion fitted on the TRAIN seasons only
  goalie       saves mu = expected shots against x save% (last 30 starts, shrunk to .900 with 300 shots),
               expected shots against = (opponent shots for + own team shots against, last 20) / 2;
               normal with sd fitted on TRAIN residuals; starter = the team's goalie with the most ice time.
TRAIN = every season before 2025/26, TEST = 2025/26 + 2026/27 so far (never used for fitting).
Pass (project rule): every band from 0.80 up wins >= 82% with n >= 200, and TEST >= 82%.

  python nhl_props_backtest.py     -> prints + reports/nhl_props_calib.json
"""
import collections, json, math, sqlite3, statistics as S
from pathlib import Path

HERE = Path(__file__).parent
DB = HERE.parent / "tracking" / "nhl" / "nhl_boxscores.db"
TEST_SEASON = 20252026
LADDER = {"sog": [1, 2, 3, 4, 5], "points": [1, 2], "assists": [1, 2], "goals": [1]}
SAVES = list(range(14, 37, 2))


def mins(t):
    try:
        m, s = t.split(":"); return int(m) + int(s) / 60
    except Exception:
        return 0.0


def pois_ge(k, lam):
    return 1 - sum(math.exp(-lam) * lam ** i / math.factorial(i) for i in range(k))


def nb_ge(k, lam, r):
    """P(X >= k), negative binomial with mean lam and size r (variance lam + lam^2 / r)"""
    if r is None or r > 1e5:
        return pois_ge(k, lam)
    p = r / (r + lam)
    pm, cdf = p ** r, 0.0
    for i in range(k):
        cdf += pm
        pm *= (i + r) / (i + 1) * (1 - p)
    return 1 - cdf


def Phi(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def band(p):
    return "0.90+" if p >= .90 else f"{math.floor(p * 20) / 20:.2f}"


def load():
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    games = c.execute("select game_id, season, game_date, home_team, away_team, home_sog, away_sog from games "
                      "where home_score is not null order by game_date, game_id").fetchall()
    sk = collections.defaultdict(list)
    for r in c.execute("select game_id, team, player_id, sog, points, assists, goals, toi from skaters"):
        sk[r[0]].append(r)
    gl = collections.defaultdict(list)
    for r in c.execute("select game_id, team, player_id, saves, shots_against, toi from goalies"):
        gl[r[0]].append(r)
    return games, sk, gl


def run(games, sk, gl, nb_r=None, opp_pow=0.5, collect=None):
    """one chronological pass; returns list of (part, market, k, p, won) predictions"""
    ph = collections.defaultdict(lambda: collections.deque(maxlen=40))      # player -> [(sog, pts, ast, goals)]
    tsf = collections.defaultdict(lambda: collections.deque(maxlen=20))     # team shots for
    tsa = collections.defaultdict(lambda: collections.deque(maxlen=20))     # team shots against
    gh = collections.defaultdict(lambda: collections.deque(maxlen=30))      # goalie -> [(saves, shots against)]
    league = collections.deque(maxlen=400)
    out = []
    for gid, season, date, home, away, hs, as_ in games:
        part = "TEST" if season >= TEST_SEASON else "train"  # 2025/26 + 2026/27 so far: never used for fitting
        lg_avg = S.mean(league) if len(league) >= 100 else 30.0
        for team, opp in ((home, away), (away, home)):
            # skaters
            for _, t, pid, sog, pts, ast, gls, toi in (r for r in sk[gid] if r[1] == team):
                H = ph[pid]
                if len(H) >= 10 and sog is not None:
                    for j, (mk, val) in enumerate((("sog", sog), ("points", pts), ("assists", ast), ("goals", gls))):
                        v = [h[j] for h in H]
                        lam = 0.5 * S.mean(v[-10:]) + 0.5 * S.mean(v)
                        if mk == "sog" and len(tsa[opp]) >= 10:
                            lam *= (S.mean(tsa[opp]) / lg_avg) ** opp_pow
                        for k in LADDER[mk]:
                            p = nb_ge(k, max(lam, 0.01), nb_r.get(mk) if nb_r else None)
                            out.append((part, f"{mk} {k}+", p, val >= k, lam, val))
            # goalie: starter = most ice time
            gs = [r for r in gl[gid] if r[1] == team]
            if gs:
                _, _, gid_p, sv, sa, toi = max(gs, key=lambda r: mins(r[5]))
                G = gh[gid_p]
                if len(G) >= 8 and len(tsf[opp]) >= 10 and len(tsa[team]) >= 10:
                    tot_sv, tot_sa = sum(x[0] for x in G), sum(x[1] for x in G)
                    svp = (tot_sv + 0.900 * 300) / (tot_sa + 300)
                    mu = (S.mean(tsf[opp]) + S.mean(tsa[team])) / 2 * svp
                    sd = (nb_r or {}).get("saves_sd", 6.0)
                    real = sum(r[3] for r in gs if r[2] == gid_p)
                    for k in SAVES:
                        out.append((part, f"saves {k}+", 1 - Phi((k - 0.5 - mu) / sd), real >= k, mu, real))
        # update history after the game
        for _, t, pid, sog, pts, ast, gls, toi in sk[gid]:
            if sog is not None:
                ph[pid].append((sog, pts, ast, gls))
        for team, f, a in ((home, hs, as_), (away, as_, hs)):
            if f is not None and a is not None:
                tsf[team].append(f); tsa[team].append(a); league.append(f)
        for team in (home, away):
            gs = [r for r in gl[gid] if r[1] == team]
            if gs:
                st = max(gs, key=lambda r: mins(r[5]))
                if st[4]:
                    gh[st[2]].append((st[3], st[4]))
    return out


def fit(pred):
    """dispersion per market and saves sd, from TRAIN predictions only"""
    r = {}
    for mk in ("sog", "points", "assists", "goals"):
        rows = [(lam, val) for part, m, p, won, lam, val in pred if part == "train" and m == f"{mk} 1+"]
        mean_lam = S.mean(l for l, _ in rows)
        var_res = S.mean((v - l) ** 2 for l, v in rows)
        excess = var_res - mean_lam
        r[mk] = (S.mean(l * l for l, _ in rows) / excess) if excess > 0 else None
    rows = [(mu, val) for part, m, p, won, mu, val in pred if part == "train" and m == "saves 14+"]
    r["saves_sd"] = math.sqrt(S.mean((v - mu) ** 2 for mu, v in rows))
    return r


def table(pred, label):
    res = collections.defaultdict(lambda: [0, 0])
    for part, m, p, won, *_ in pred:
        if p < 0.70:
            continue
        for key in (m, f"{m} {part}"):
            res[(key, band(p))][0] += won; res[(key, band(p))][1] += 1
    out = {}
    for (k, b), v in sorted(res.items()):
        out.setdefault(k, {})[b] = v
    print(f"\n=== {label}: model said -> really happened (TEST = 2025/26 + 2026/27 in brackets)")
    for k, B in out.items():
        if k.endswith("train") or k.endswith("TEST"):
            continue
        cells = []
        for b, (w, n) in sorted(B.items()):
            if n >= 50:
                tw, tn = out.get(k + " TEST", {}).get(b, [0, 0])
                cells.append(f"{b}: {w / n:5.1%} (n={n}" + (f", test {tw / tn:.0%})" if tn >= 30 else ")"))
        if cells:
            print(f"  {k:11} " + " | ".join(cells))
    return out


def main():
    games, sk, gl = load()
    print(f"{len(games)} games; seasons {sorted({g[1] for g in games})}")
    base = run(games, sk, gl)
    par = fit(base)
    print("fitted on TRAIN:", {k: (round(v, 2) if v else v) for k, v in par.items()})
    table(base, "POISSON (skaters), saves sd 6")
    pred = run(games, sk, gl, nb_r=par)
    out = table(pred, "NEGATIVE BINOMIAL (dispersion fitted on train), saves sd fitted")
    (HERE / "reports" / "nhl_props_calib.json").write_text(json.dumps({"params": par, "calib": out}, indent=1))


if __name__ == "__main__":
    main()
