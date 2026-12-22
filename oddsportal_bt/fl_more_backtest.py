"""Replay our LIVE football stat model (fb_stats_picks.py model2 + reports/fb_model2.json) on the 61 EXTRA leagues
collected by collect_fs_more_leagues.py (flashscore.db, 2022 -> current) and measure: when the model says 80%,
how often did it really happen?  Same method as fl_backtest.py (22 FootyStats leagues).

Markets: corners FT/1H, shots on target FT/1H, offsides FT, goals FT/1H (from the scores), cards FT
(Flashscore yellow + 2 x red; counting not checked against Sportradar -> longshot caps cards at Tier 2).
Each team's previous 10 league matches (5+ needed). TEST = matches from 2025-07-01.

Keys in reports/fl_more_calib.json:
  "stat/per/who side"            -> band -> [won, n]      pooled over the 61 leagues
  "stat/per/who side TEST"       -> band -> [won, n]
  "{league} | stat/per/who side" -> "0.80+"/"0.70" -> [won, n],  and "... TEST" the same for TEST matches
Tier 1 (longshot.flm_tier): pooled band >= 82% (n >= 200) and pooled TEST band >= 82%, AND the league's own
model-80%+ record >= 82% on n >= 200 with its TEST part >= 82%.  A new league never gets Tier 1 on the pool alone.

  python fl_more_backtest.py
"""
import collections, datetime as dt, json, math, re, sqlite3, statistics as S
from pathlib import Path

HERE = Path(__file__).parent
M2 = json.load(open(HERE / "reports" / "fb_model2.json"))
TEST_FROM = dt.datetime(2025, 7, 1).timestamp()
FIELD = {"corners": "corners", "sot": "shots_on_target", "offsides": "offsides"}
STATS = [("corners", "ft"), ("corners", "h1"), ("sot", "ft"), ("sot", "h1"), ("offsides", "ft"),
         ("goals", "ft"), ("goals", "h1"), ("cards", "ft")]
LINES = {("corners", "ft", "tot"): [7.5, 8.5, 9.5, 10.5, 11.5, 12.5], ("corners", "ft", "team"): [2.5, 3.5, 4.5, 5.5, 6.5, 7.5],
         ("corners", "h1", "tot"): [2.5, 3.5, 4.5, 5.5, 6.5], ("corners", "h1", "team"): [0.5, 1.5, 2.5, 3.5, 4.5],
         ("sot", "ft", "tot"): [5.5, 6.5, 7.5, 8.5, 9.5, 10.5, 11.5], ("sot", "ft", "team"): [1.5, 2.5, 3.5, 4.5, 5.5, 6.5],
         ("sot", "h1", "tot"): [1.5, 2.5, 3.5, 4.5, 5.5], ("sot", "h1", "team"): [0.5, 1.5, 2.5, 3.5],
         ("offsides", "ft", "tot"): [1.5, 2.5, 3.5, 4.5, 5.5], ("offsides", "ft", "team"): [0.5, 1.5, 2.5, 3.5],
         ("goals", "ft", "tot"): [0.5, 1.5, 2.5, 3.5, 4.5], ("goals", "ft", "team"): [0.5, 1.5, 2.5, 3.5],
         ("goals", "h1", "tot"): [0.5, 1.5, 2.5], ("goals", "h1", "team"): [0.5, 1.5],
         ("cards", "ft", "tot"): [2.5, 3.5, 4.5, 5.5, 6.5], ("cards", "ft", "team"): [0.5, 1.5, 2.5, 3.5]}


def more_leagues():
    src = (HERE / "collect_fs_more_leagues.py").read_text(encoding="utf-8")
    return re.findall(r'"([a-z0-9-]+/[a-z0-9-]+)"', src[src.index("LEAGUES = {"):src.index("}", src.index("LEAGUES = {"))])


def load(leagues):
    c = sqlite3.connect(f"file:{HERE / 'flashscore.db'}?mode=ro", uri=True)
    G = []
    q = ("select league, timestamp, home_team, away_team, home_score, away_score, home_ht, away_ht, home_ft_json, away_ft_json, "
         "home_1h_json, away_1h_json from fs_matches where sport='football' and home_score is not null and league in (%s) "
         "order by timestamp" % ",".join("?" * len(leagues)))
    for lg, ts, h, a, hs, as_, hh, ah, hft, aft, h1h, a1h in c.execute(q, leagues):
        st = {"goals": {"ft": (hs, as_)}}
        if hh is not None and ah is not None:
            st["goals"]["h1"] = (hh, ah)
        F = {"ft": (json.loads(hft), json.loads(aft)) if hft and aft else None,
             "h1": (json.loads(h1h), json.loads(a1h)) if h1h and a1h else None}
        for s, fld in FIELD.items():
            for per in ("ft", "h1"):
                if F[per] is None:
                    continue
                x, y = F[per][0].get(fld), F[per][1].get(fld)
                if x is not None and y is not None:
                    st.setdefault(s, {})[per] = (x, y)
        if F["ft"]:
            yx, yy = F["ft"][0].get("yellow_cards"), F["ft"][1].get("yellow_cards")
            if yx is not None and yy is not None:
                st["cards"] = {"ft": (yx + 2 * (F["ft"][0].get("red_cards") or 0), yy + 2 * (F["ft"][1].get("red_cards") or 0))}
        G.append((ts, lg, h, a, st))
    return G


def Phi(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def p_over(L, mu, sd, poisson):
    if poisson:
        k = int(math.floor(L))
        return 1 - sum(math.exp(-mu) * mu ** i / math.factorial(i) for i in range(k + 1))
    return 1 - Phi((L - mu) / sd)


def band(p):
    return "0.90+" if p >= .90 else f"{math.floor(p * 20) / 20:.2f}"


def main():
    LG = more_leagues()
    G = load(LG)
    print(f"{len(G)} finished matches, {len({g[1] for g in G})} leagues, TEST = from 2025-07-01\n")
    hist = collections.defaultdict(lambda: collections.deque(maxlen=10))
    res = collections.defaultdict(lambda: [0, 0])
    for ts, lg, h, a, st in G:
        H, A = hist[(lg, h)], hist[(lg, a)]
        part = "TEST" if ts >= TEST_FROM else "train"
        if len(H) >= 5 and len(A) >= 5:
            def avg(R, s, per, k):
                v = [x[s][per][k if side == 0 else 1 - k] for x, side in R if s in x and per in x[s]]
                return S.mean(v) if len(v) >= 5 else None
            gd = lambda R: S.mean((x["goals"]["ft"][0] - x["goals"]["ft"][1]) * (1 if side == 0 else -1) for x, side in R)
            sg = gd(H) - gd(A)
            for s, per in STATS:
                if s not in st or per not in st[s]:
                    continue
                hf, ha, af, aa = avg(H, s, per, 0), avg(H, s, per, 1), avg(A, s, per, 0), avg(A, s, per, 1)
                mh, ma = M2.get(f"{s}/{per}/home"), M2.get(f"{s}/{per}/away")
                if None in (hf, ha, af, aa) or not mh or not ma:
                    continue
                muh = max(mh["b"][0] + mh["b"][1] * hf + mh["b"][2] * aa + mh["b"][3] * sg, 0.05)
                mua = max(ma["b"][0] + ma["b"][1] * af + ma["b"][2] * ha + ma["b"][3] * (-sg), 0.05)
                act = st[s][per]
                for who, mu, sd, val, lines in (("home", muh, mh["sd"], act[0], LINES[(s, per, "team")]),
                                                ("away", mua, ma["sd"], act[1], LINES[(s, per, "team")]),
                                                ("tot", muh + mua, math.sqrt(mh["sd"] ** 2 + ma["sd"] ** 2), act[0] + act[1], LINES[(s, per, "tot")])):
                    for L in lines:
                        po = p_over(L, mu, sd, s == "goals")  # same as the live picker: goals Poisson, the rest fixed_sd
                        for side, p, won in (("Over", po, val > L), ("Under", 1 - po, val < L)):
                            if p < 0.70:
                                continue
                            w2 = "team" if who != "tot" else "tot"
                            k = f"{s}/{per}/{w2} {side}"
                            lb = "0.80+" if p >= .80 else "0.70"
                            for key, b in ((k, band(p)), (f"{k} {part}", band(p)), (f"{lg} | {k}", lb)):
                                res[(key, b)][0] += won; res[(key, b)][1] += 1
                            if part == "TEST":
                                res[(f"{lg} | {k} TEST", lb)][0] += won; res[(f"{lg} | {k} TEST", lb)][1] += 1
        hist[(lg, h)].append((st, 0)); hist[(lg, a)].append((st, 1))
    out = {}
    for (k, b), v in sorted(res.items()):
        out.setdefault(k, {})[b] = v
    (HERE / "reports" / "fl_more_calib.json").write_text(json.dumps(out, indent=1))

    print("=== POOLED (61 leagues): model said -> really happened   (n >= 200 shown)")
    for k, B in out.items():
        if "|" in k or k.endswith("train") or k.endswith("TEST"):
            continue
        cells = []
        for b, (w, n) in sorted(B.items()):
            if n >= 200:
                tw, tn = out.get(k + " TEST", {}).get(b, [0, 0])
                cells.append(f"{b}: {w / n:5.1%} (n={n}" + (f", test {tw / tn:.0%})" if tn >= 50 else ")"))
        if cells:
            print(f"  {k:26} " + " | ".join(cells))

    print("\n=== LEAGUE x MARKET that can reach Tier 1 (league's own model-80%+: n >= 200, >= 82%, TEST >= 82%)")
    passed = collections.Counter()
    for k, B in sorted(out.items()):
        if "|" not in k or k.endswith("TEST"):
            continue
        w, n = B.get("0.80+", [0, 0])
        tw, tn = out.get(k + " TEST", {}).get("0.80+", [0, 0])
        if n >= 200 and w / n >= .82 and tn and tw / tn >= .82:
            passed[k.split(" | ")[0]] += 1
            print(f"  {k:60} n={n:5} {w / n:5.1%}  TEST n={tn:4} {tw / tn:5.1%}")
    print(f"\n{len(passed)} of {len(LG)} leagues have at least one league-proven market")
    print("leagues with none:", [l for l in LG if l not in passed])


if __name__ == "__main__":
    main()
