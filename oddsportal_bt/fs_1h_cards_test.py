"""First-half bookings test on FootyStats (free example key = Premier League only), 2019/20 - 2025/26.

Same model as fd_backtest.py / fb_stats_picks.py: each team's last 10 matches,
mu = (team's 1H cards + opponent's 1H cards conceded-by-opponents) / 2, normal with sd = max(spread, sqrt(mu)).
For team 1H cards Under/Over and match 1H cards Under/Over: when the model says 80%, how often did it happen?
Raw match files cached in ../tracking/footystats/.

  python fs_1h_cards_test.py
"""
import collections, json, math, statistics as S, time, urllib.request
from pathlib import Path

HERE = Path(__file__).parent
CACHE = HERE.parent / "tracking" / "footystats"; CACHE.mkdir(parents=True, exist_ok=True)
SEASONS = {2012: "2019/20", 4759: "2020/21", 6135: "2021/22", 7704: "2022/23", 9660: "2023/24",
           12325: "2024/25", 15050: "2025/26"}  # 2026/27 is refused on the free key


def season(sid):
    f = CACHE / f"epl_{sid}.json"
    if not f.exists():
        url = f"https://api.football-data-api.com/league-matches?key=example&season_id={sid}"
        f.write_bytes(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=60).read())
        time.sleep(1)
    return json.loads(f.read_text())["data"]


def ncdf(x, mu, sd):
    return 0.5 * (1 + math.erf((x - mu) / (sd * math.sqrt(2))))


def band(p):
    return "0.90+" if p >= .90 else f"{math.floor(p * 20) / 20:.2f}"


def main():
    M = [m for sid in SEASONS for m in season(sid) if m.get("status") == "complete"]
    M.sort(key=lambda m: m["date_unix"])
    ok = [m for m in M if m.get("card_timings_recorded") and m.get("team_a_fh_cards", -1) >= 0 and m.get("team_b_fh_cards", -1) >= 0]
    print(f"{len(M)} finished EPL matches, {len(ok)} with first-half card timings")
    hist = collections.defaultdict(lambda: collections.deque(maxlen=10))  # team -> (1H cards for, 1H cards of opponent)
    res = collections.defaultdict(lambda: [0, 0])
    base = collections.Counter()
    for m in ok:
        a, b = m["homeID"], m["awayID"]
        ca, cb = m["team_a_fh_cards"], m["team_b_fh_cards"]
        base["home 1H cards >=2"] += ca >= 2; base["away 1H cards >=2"] += cb >= 2; base["n"] += 1
        A, B = hist[a], hist[b]
        if len(A) >= 6 and len(B) >= 6:
            tf = lambda D: [x[0] for x in D]; oa = lambda D: [x[1] for x in D]
            legs = []
            for T, O, act, who in ((A, B, ca, "team"), (B, A, cb, "team")):
                xs = tf(T) + oa(O)
                mu = S.mean(xs); sd = max(S.pstdev(xs), math.sqrt(max(mu, 0.1)))
                legs += [(who, L, mu, sd, act) for L in (0.5, 1.5, 2.5)]
            xs = [x[0] + x[1] for x in A] + [x[0] + x[1] for x in B]
            mu = S.mean(xs); sd = max(S.pstdev(xs), math.sqrt(max(mu, 0.1)))
            legs += [("match", L, mu, sd, ca + cb) for L in (1.5, 2.5, 3.5)]
            for who, L, mu, sd, act in legs:
                pu = ncdf(L, mu, sd)
                for sel, p, won in (("Under", pu, act < L), ("Over", 1 - pu, act > L)):
                    if p >= 0.70:
                        for k in ((f"football 1H {who} booking {sel}", band(p)), (f"football 1H {who} booking {sel} {L}", band(p))):
                            res[k][0] += won; res[k][1] += 1
        hist[a].append((ca, cb)); hist[b].append((cb, ca))
    n = base["n"]
    print(f"base rate: home team 2+ first-half cards {base['home 1H cards >=2'] / n:.1%}, away {base['away 1H cards >=2'] / n:.1%}\n")
    out = {}
    for (t, b), (w, k) in sorted(res.items()):
        out.setdefault(t, {})[b] = [w, k]
    for t, B in out.items():
        line = "  ".join(f"{b}: {w / k:5.1%} (n={k})" for b, (w, k) in sorted(B.items()) if k >= 30)
        if line:
            print(f"{t:42} {line}")
    (HERE / "reports" / "fs_1h_cards_calib.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
