"""Best 'Highest Scoring Half = 2nd half' picks on SportyBet (market 52), ranked by estimated chance x price.

Chance estimate (from reports/hsh_team_test.txt, 119k games):
  base  = historical 2H rate for SportyBet's own draw-chance band (goal-heavy games higher)
  team  = both teams' last-20 2H rate (OddsPortal results), slope ~0.13 (team effect is weak)
  league= league's last-400 2H rate, slope ~0.3
Filters: senior men's leagues only, both teams found in OddsPortal history with 10+ games.

  python hsh_best.py --to 2026-12-06 [--n 18]
"""
import argparse, collections, csv, datetime as dt, re, sqlite3, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tracking"))
from ht_paper import API, banned
from book_favs import norm, sim, http, sporty_events


def get(url):
    try:
        return http(url)
    except Exception:
        return {}

HERE = Path(__file__).parent


def history():
    con = sqlite3.connect(HERE / "op_backtest.db")
    since = int(time.time()) - 400 * 86400
    team = collections.defaultdict(list)   # norm(name) -> [(ts, res, league)]
    lg = collections.defaultdict(list)
    for h, a, ts, lu, p in con.execute("SELECT home, away, ts, league_url, partial FROM matches WHERE sport='football' AND ts>=? ORDER BY ts", (since,)):
        m = re.findall(r"(\d+):(\d+)", p or "")
        if len(m) < 2:
            continue
        g1 = int(m[0][0]) + int(m[0][1]); g2 = int(m[1][0]) + int(m[1][1])
        res = g2 > g1
        team[norm(h)].append(res); team[norm(a)].append(res); lg[lu].append((norm(h), res))
    league_of = {}
    for lu, L in lg.items():
        for t, _ in L:
            league_of[t] = lu
    lrate = {lu: sum(r for _, r in L[-400:]) / len(L[-400:]) for lu, L in lg.items() if len(L) >= 150}
    return team, league_of, lrate


def band_rates():
    c = collections.defaultdict(lambda: [0, 0])
    for r in csv.DictReader(open(HERE / "reports" / "hsh_games.csv", encoding="utf-8")):
        b = min(int(float(r["pd"]) * 50), 17)
        c[b][0] += 1; c[b][1] += int(r["g2"]) > int(r["g1"])
    return {b: w / n for b, (n, w) in c.items() if n >= 500}


def find(team, name):
    k = norm(name)
    if k in team:
        return k
    if not hasattr(find, "idx"):
        find.idx = collections.defaultdict(list)
        for t in team:
            for w in t.split():
                if len(w) >= 4:
                    find.idx[w].append(t)
    cand = {t for w in k.split() if len(w) >= 4 for t in find.idx.get(w, [])}
    best = max(cand, key=lambda t: sim(name, t), default=None)
    return best if best and sim(name, best) >= 0.85 else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--to", default=str(dt.date.today() + dt.timedelta(days=3)))
    ap.add_argument("--n", type=int, default=18)
    a = ap.parse_args()
    end = dt.datetime.combine(dt.date.fromisoformat(a.to), dt.time(23, 59)).timestamp() * 1000
    now = time.time() * 1000 + 30 * 60 * 1000
    team, league_of, lrate = history()
    rates = band_rates()
    evs = {e["eventId"]: {**e, "_lg": e["_tour"]} for e in sporty_events("1,52")}
    out = []
    for e in evs.values():
        if banned(e["_lg"]) or not now <= e.get("estimateStartTime", 0) <= end:
            continue
        mk = {str(m.get("id")): {o["desc"]: float(o["odds"]) for o in m.get("outcomes") or [] if o.get("odds")} for m in e.get("markets") or []}
        x, h = mk.get("1") or {}, mk.get("52") or {}
        if len(x) < 3 or "2nd half" not in h:
            continue
        inv = {k: 1 / v for k, v in x.items()}
        pd = inv.get("Draw", 0) / sum(inv.values())
        base = rates.get(min(int(pd * 50), 17))
        th, ta = find(team, e["homeTeamName"]), find(team, e["awayTeamName"])
        if base is None or not th or not ta:
            continue
        H, A = team[th][-20:], team[ta][-20:]
        if len(H) < 10 or len(A) < 10:
            continue
        tr = (sum(H) + sum(A)) / (len(H) + len(A))
        lr = lrate.get(league_of.get(th), 0.44)
        p = base + 0.13 * (tr - 0.44) + 0.3 * (lr - 0.44)
        price = h["2nd half"]
        out.append({"ko": dt.datetime.fromtimestamp(e["estimateStartTime"] / 1000), "lg": e["_lg"], "game": f"{e['homeTeamName']} v {e['awayTeamName']}",
                    "price": price, "p": p, "ev": p * price - 1, "pd": pd, "tr": tr, "lr": lr, "eventId": e["eventId"],
                    "outcomeId": next((o["id"] for m in e.get("markets") or [] if str(m.get("id")) == "52" for o in m.get("outcomes") or [] if o.get("desc") == "2nd half"), None)})
    out.sort(key=lambda r: -r["ev"])
    print(f"{len(evs)} SportyBet games scanned, {len(out)} with history for both teams\n")
    print(f"{'#':>2} {'kick-off':<12} {'game':<46} {'league':<34} {'price':>5} {'chance':>6} {'EV':>6} | draw% team2H league2H")
    for i, r in enumerate(out[:a.n], 1):
        print(f"{i:2d} {r['ko']:%a %d %H:%M} {r['game'][:46]:<46} {r['lg'][:34]:<34} {r['price']:5.2f} {r['p']:6.1%} {r['ev']:+6.1%} | {r['pd']:.0%} {r['tr']:.0%} {r['lr']:.0%}")
    top = out[:a.n]
    odds = 1.0; pw = 1.0
    for r in top:
        odds *= r["price"]; pw *= r["p"]
    print(f"\nall {len(top)} together: odds {odds:,.0f} | estimated chance all win {pw:.6%} (1 in {1/pw:,.0f})")
    for k in (2, 3, 4, 5):
        o = 1.0; q = 1.0
        for r in top[:k]:
            o *= r["price"]; q *= r["p"]
        print(f"top {k}: odds {o:,.1f} | chance {q:.1%}")
    import json
    (HERE / "reports" / f"hsh_best_{dt.date.today()}.json").write_text(json.dumps(
        [{**r, "ko": f"{r['ko']:%Y-%m-%d %H:%M}"} for r in top], indent=1))


if __name__ == "__main__":
    main()
