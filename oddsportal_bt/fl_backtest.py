"""Replay our LIVE football stat model (fb_stats_picks.py model2 + reports/fb_model2.json) on the Flashscore database
(oddsportal_bt/flashscore.db: 22 leagues, 2022/23 -> current, team stats per match for FT and 1st half) and measure:
when the model says 80%, how often did it really happen?

Adds what FootyStats could not test: throw-ins, offsides, 1st-half corners, 1st-half shots on target (FT + 1H),
plus FT corners / FT shots on target as a cross-check of fs_backtest.py. Goal kicks are NOT tested: Flashscore has them
for the current season only. Each team's previous 10 league matches, same features as the live model.
TEST = matches from 2025-07-01 (never seen when the model was fitted).

  python fl_backtest.py      -> prints + reports/fl_calib.json   (keys "stat/per/who side" -> band -> [won, n])
"""
import collections, datetime as dt, json, math, sqlite3, statistics as S
from pathlib import Path

HERE = Path(__file__).parent
M2 = json.load(open(HERE / "reports" / "fb_model2.json"))
TEST_FROM = dt.datetime(2025, 7, 1).timestamp()
FIELD = {"corners": "corners", "sot": "shots_on_target", "throwins": "throw_ins", "offsides": "offsides"}
STATS = [("corners", "ft"), ("corners", "h1"), ("sot", "ft"), ("sot", "h1"), ("throwins", "ft"), ("throwins", "h1"),
         ("offsides", "ft"), ("offsides", "h1")]
LINES = {("corners", "ft", "tot"): [7.5, 8.5, 9.5, 10.5, 11.5, 12.5], ("corners", "ft", "team"): [2.5, 3.5, 4.5, 5.5, 6.5, 7.5],
         ("corners", "h1", "tot"): [2.5, 3.5, 4.5, 5.5, 6.5], ("corners", "h1", "team"): [0.5, 1.5, 2.5, 3.5, 4.5],
         ("sot", "ft", "tot"): [5.5, 6.5, 7.5, 8.5, 9.5, 10.5, 11.5], ("sot", "ft", "team"): [1.5, 2.5, 3.5, 4.5, 5.5, 6.5],
         ("sot", "h1", "tot"): [1.5, 2.5, 3.5, 4.5, 5.5], ("sot", "h1", "team"): [0.5, 1.5, 2.5, 3.5],
         ("throwins", "ft", "tot"): [33.5, 35.5, 37.5, 39.5, 41.5, 43.5, 45.5, 47.5], ("throwins", "ft", "team"): [14.5, 16.5, 18.5, 20.5, 22.5, 24.5],
         ("throwins", "h1", "tot"): [16.5, 17.5, 18.5, 19.5, 20.5, 21.5, 22.5], ("throwins", "h1", "team"): [7.5, 8.5, 9.5, 10.5, 11.5],
         ("offsides", "ft", "tot"): [1.5, 2.5, 3.5, 4.5, 5.5], ("offsides", "ft", "team"): [0.5, 1.5, 2.5, 3.5],
         ("offsides", "h1", "tot"): [0.5, 1.5, 2.5], ("offsides", "h1", "team"): [0.5, 1.5]}


def load():
    c = sqlite3.connect(f"file:{HERE / 'flashscore.db'}?mode=ro", uri=True)
    G = []
    for lg, ts, h, a, hs, as_, hft, aft, h1h, a1h in c.execute(
            "select league, timestamp, home_team, away_team, home_score, away_score, home_ft_json, away_ft_json, home_1h_json, away_1h_json "
            "from fs_matches where sport='football' and home_ft_json is not null and home_score is not null order by timestamp"):
        F = {"ft": (json.loads(hft), json.loads(aft)), "h1": (json.loads(h1h), json.loads(a1h)) if h1h and a1h else None}
        st = {"goals": {"ft": (hs, as_)}}
        for s, fld in FIELD.items():
            for per in ("ft", "h1"):
                if F[per] is None:
                    continue
                x, y = F[per][0].get(fld), F[per][1].get(fld)
                if x is not None and y is not None:
                    st.setdefault(s, {})[per] = (x, y)
        G.append((ts, lg, h, a, st))
    return G


def Phi(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def band(p):
    return "0.90+" if p >= .90 else f"{math.floor(p * 20) / 20:.2f}"


def main():
    G = load()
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
                        po = 1 - Phi((L - mu) / sd)  # same "fixed_sd" normal the live picker uses
                        for side, p, won in (("Over", po, val > L), ("Under", 1 - po, val < L)):
                            if p < 0.70:
                                continue
                            w2 = "team" if who != "tot" else "tot"
                            for key in (f"{s}/{per}/{w2} {side}", f"{s}/{per}/{w2} {side} {part}", f"{lg} | {s}/{per}/{w2} {side}"):
                                b = band(p) if "|" not in key else ("0.80+" if p >= .80 else "0.70")
                                res[(key, b)][0] += won; res[(key, b)][1] += 1
        hist[(lg, h)].append((st, 0)); hist[(lg, a)].append((st, 1))
    out = {}
    for (k, b), v in sorted(res.items()):
        out.setdefault(k, {})[b] = v
    (HERE / "reports" / "fl_calib.json").write_text(json.dumps(out, indent=1))
    print("=== POOLED (all leagues): model said -> really happened   (pass = every band from 0.80 up >= 82%, n >= 200, TEST >= 82%)")
    for k, B in out.items():
        if "|" in k or k.endswith("train") or k.endswith("TEST"):
            continue
        cells = []
        for b, (w, n) in sorted(B.items()):
            if n >= 100:
                tw, tn = out.get(k + " TEST", {}).get(b, [0, 0])
                cells.append(f"{b}: {w / n:5.1%} (n={n}" + (f", test {tw / tn:.0%})" if tn >= 50 else ")"))
        if cells:
            print(f"  {k:26} " + " | ".join(cells))
    print("\n=== BY LEAGUE, model said 80%+ (150+ games), below 80% only")
    for k, B in sorted(out.items()):
        if "|" in k and "0.80+" in B and B["0.80+"][1] >= 150 and B["0.80+"][0] / B["0.80+"][1] < .80:
            w, n = B["0.80+"]
            print(f"  {k:58} n={n:5}  {w / n:5.1%}")


if __name__ == "__main__":
    main()
