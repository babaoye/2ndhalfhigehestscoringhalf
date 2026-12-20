"""Replay our LIVE football stat model (fb_stats_picks.py model2 + reports/fb_model2.json) on FootyStats match CSVs
(22 leagues x 5 seasons, tracking/footystats/csv) and measure: when it says 80%, how often did it happen?

Stats in the CSVs: corners, shots on target, bookings, fouls, goals (full match) + bookings, goals (1st half).
Bookings are SportyBet points: yellow 1 + red 2 (full match). 1st-half: FootyStats gives a card COUNT only
(a 1st-half red counts 1 instead of 2 - rare, slightly flatters Unders).
Each team's previous 10 league matches; same features as the live model. TEST = matches from 2025-07-01.

  python fs_backtest.py      -> prints + reports/fs_calib.json   (keys "stat/per/who side" -> band -> [won, n])
"""
import collections, csv, datetime as dt, glob, json, math, re, statistics as S
from pathlib import Path

HERE = Path(__file__).parent
CSV = HERE.parent / "tracking" / "footystats" / "csv"
M2 = json.load(open(HERE / "reports" / "fb_model2.json"))
TEST_FROM = dt.datetime(2025, 7, 1).timestamp()
LINES = {("corners", "ft", "tot"): [7.5, 8.5, 9.5, 10.5, 11.5, 12.5], ("corners", "ft", "team"): [2.5, 3.5, 4.5, 5.5, 6.5, 7.5],
         ("sot", "ft", "tot"): [5.5, 6.5, 7.5, 8.5, 9.5, 10.5, 11.5], ("sot", "ft", "team"): [1.5, 2.5, 3.5, 4.5, 5.5, 6.5],
         ("cards", "ft", "tot"): [2.5, 3.5, 4.5, 5.5, 6.5], ("cards", "ft", "team"): [0.5, 1.5, 2.5, 3.5],
         ("cards", "h1", "tot"): [0.5, 1.5, 2.5, 3.5], ("cards", "h1", "team"): [0.5, 1.5, 2.5],
         ("fouls", "ft", "tot"): [18.5, 20.5, 22.5, 24.5, 26.5, 28.5], ("fouls", "ft", "team"): [8.5, 9.5, 10.5, 11.5, 12.5, 13.5, 14.5],
         ("goals", "ft", "tot"): [1.5, 2.5, 3.5, 4.5], ("goals", "ft", "team"): [0.5, 1.5, 2.5, 3.5],
         ("goals", "h1", "tot"): [0.5, 1.5, 2.5], ("goals", "h1", "team"): [0.5, 1.5]}


def i(r, k):
    try:
        v = int(float(r[k]))
        return v if v >= 0 else None
    except (KeyError, ValueError, TypeError):
        return None


def stats_of(r):
    g = lambda a, b: (i(r, a), i(r, b))
    out = {}
    for st, per, (a, b) in (("corners", "ft", ("home_team_corner_count", "away_team_corner_count")),
                            ("sot", "ft", ("home_team_shots_on_target", "away_team_shots_on_target")),
                            ("fouls", "ft", ("home_team_fouls", "away_team_fouls")),
                            ("goals", "ft", ("home_team_goal_count", "away_team_goal_count")),
                            ("goals", "h1", ("home_team_goal_count_half_time", "away_team_goal_count_half_time")),
                            ("cards", "h1", ("home_team_first_half_cards", "away_team_first_half_cards"))):
        h, w = g(a, b)
        if h is not None and w is not None:
            out.setdefault(st, {})[per] = (h, w)
    yh, ya, rh, ra = (i(r, k) for k in ("home_team_yellow_cards", "away_team_yellow_cards", "home_team_red_cards", "away_team_red_cards"))
    if None not in (yh, ya, rh, ra):
        out.setdefault("cards", {})["ft"] = (yh + 2 * rh, ya + 2 * ra)
    # FootyStats writes 0 shots/fouls/corners when a league has no stat feed: drop all-zero stat pairs
    for st in ("corners", "sot", "fouls"):
        if st in out and out[st]["ft"] == (0, 0):
            del out[st]
    return out


def load():
    games = []
    for f in sorted(CSV.glob("*.csv")):
        lg = f.name.split("-matches-")[0]
        for r in csv.DictReader(open(f, encoding="utf-8", errors="ignore")):
            if r.get("status") != "complete":
                continue
            try:
                ts = int(r["timestamp"])
            except (KeyError, ValueError):
                continue
            games.append((ts, lg, r["home_team_name"], r["away_team_name"], stats_of(r)))
    games.sort()
    seen, out = set(), []
    for g in games:  # the same match can sit in two overlapping season files
        k = (g[0], g[2], g[3])
        if k not in seen:
            seen.add(k); out.append(g)
    return out


def Phi(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def band(p):
    return "0.90+" if p >= .90 else f"{math.floor(p * 20) / 20:.2f}"


def main():
    G = load()
    print(f"{len(G)} finished matches, {len({g[1] for g in G})} leagues, TEST = from 2025-07-01\n")
    hist = collections.defaultdict(lambda: collections.deque(maxlen=10))  # (league, team) -> [stats dict, side 0/1]
    res = collections.defaultdict(lambda: [0, 0])
    for ts, lg, h, a, st in G:
        H, A = hist[(lg, h)], hist[(lg, a)]
        part = "TEST" if ts >= TEST_FROM else "train"
        if len(H) >= 5 and len(A) >= 5:
            def avg(R, s, per, k):
                v = [x[s][per][k if side == 0 else 1 - k] for x, side in R if s in x and per in x[s]]
                return S.mean(v) if len(v) >= 5 else None
            gd = lambda R: S.mean((x["goals"]["ft"][0] - x["goals"]["ft"][1]) * (1 if side == 0 else -1) for x, side in R if "goals" in x)
            for s, per in (("corners", "ft"), ("sot", "ft"), ("cards", "ft"), ("cards", "h1"), ("fouls", "ft"), ("goals", "ft"), ("goals", "h1")):
                if s not in st or per not in st[s]:
                    continue
                hf, ha, af, aa = avg(H, s, per, 0), avg(H, s, per, 1), avg(A, s, per, 0), avg(A, s, per, 1)
                mh, ma = M2.get(f"{s}/{per}/home"), M2.get(f"{s}/{per}/away")
                if None in (hf, ha, af, aa) or not mh or not ma:
                    continue
                sg = gd(H) - gd(A)
                muh = max(mh["b"][0] + mh["b"][1] * hf + mh["b"][2] * aa + mh["b"][3] * sg, 0.05)
                mua = max(ma["b"][0] + ma["b"][1] * af + ma["b"][2] * ha + ma["b"][3] * (-sg), 0.05)
                act = st[s][per]
                legs = [("home", muh, mh["sd"], act[0], LINES[(s, per, "team")]), ("away", mua, ma["sd"], act[1], LINES[(s, per, "team")]),
                        ("tot", muh + mua, math.sqrt(mh["sd"] ** 2 + ma["sd"] ** 2), act[0] + act[1], LINES[(s, per, "tot")])]
                for who, mu, sd, val, lines in legs:
                    for L in lines:
                        if s == "goals":
                            k = math.floor(L)
                            po = 1 - sum(math.exp(-mu) * mu ** j / math.factorial(j) for j in range(k + 1))
                        else:
                            po = 1 - Phi((L - mu) / sd)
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
    (HERE / "reports" / "fs_calib.json").write_text(json.dumps(out, indent=1))
    print("=== POOLED (all leagues): model said -> really happened   (T1 = 82%+ with 200+ games)")
    for k, B in out.items():
        if "|" in k or k.endswith("train") or k.endswith("TEST"):
            continue
        cells = []
        for b, (w, n) in sorted(B.items()):
            if n >= 100:
                t = (w / n, out.get(k + " TEST", {}).get(b, [0, 0]))
                cells.append(f"{b}: {w / n:5.1%} (n={n}, test {t[1][0] / t[1][1]:.0%})" if t[1][1] >= 50 else f"{b}: {w / n:5.1%} (n={n})")
        if cells:
            print(f"  {k:28} " + " | ".join(cells))
    print("\n=== BY LEAGUE, model said 80%+  (only cells with 150+ games)")
    for k, B in sorted(out.items()):
        if "|" in k and "0.80+" in B and B["0.80+"][1] >= 150:
            w, n = B["0.80+"]
            flag = "  <-- BELOW 80%" if w / n < .80 else ("  T1" if w / n >= .82 else "")
            print(f"  {k:58} n={n:5}  {w / n:5.1%}{flag}")


if __name__ == "__main__":
    main()
