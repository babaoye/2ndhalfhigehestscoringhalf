"""Tier 1 football favourites from SportyBet prices, validated on OddsPortal history (backtest.py, 2019-2026):
  FAV : favourite to win, fair chance >= 78% and price >= 1.20 -> 394 games, won 86.0% (exp 79.0%), ROI +4.6%, both halves +
  DC  : favourite double chance, fair >= 80% and price >= 1.20 -> 242 games, won 83.1% (exp 80.4%)
Fair chance = SportyBet's own 1X2 / double-chance prices with the margin removed.
Every leg is then vetted: same fixture in API-Football, not started.

  python fav_t1.py [--to 2026-12-23] [--book]
"""
import datetime as dt, json, math, re, sys, time
from book_favs import sporty_events, apif_keys, apif_fixtures, sim
from book_batch import book

TO = sys.argv[sys.argv.index("--to") + 1] if "--to" in sys.argv else str(dt.date.today() + dt.timedelta(days=4))
SKIP = re.compile(r"women|u1\d|u2\d|youth|junior|esoccer|srl|simulated|virtual|reserve|friendly|amateur", re.I)
cut = dt.datetime.now() + dt.timedelta(minutes=30)
lag = lambda ms: dt.datetime.utcfromtimestamp(ms / 1000) + dt.timedelta(hours=1)

legs = []
evs = sporty_events("1,10")
for e in evs:
    ko = lag(e["estimateStartTime"])
    lg = e.get("_tour") or ""
    if ko < cut or ko.date() > dt.date.fromisoformat(TO) or SKIP.search(lg + e["homeTeamName"] + e["awayTeamName"]):
        continue
    mk = {str(m["id"]): {o["desc"]: (float(o["odds"]), o["id"]) for o in m.get("outcomes") or [] if o.get("odds") and o.get("isActive", 1)}
          for m in e.get("markets") or []}
    x = mk.get("1", {})
    if not all(k in x for k in ("Home", "Draw", "Away")):
        continue
    t = sum(1 / x[k][0] for k in ("Home", "Draw", "Away"))
    fair = {k: (1 / x[k][0]) / t for k in ("Home", "Draw", "Away")}
    fav = "Home" if fair["Home"] >= fair["Away"] else "Away"
    base = {"ko": f"{ko:%Y-%m-%d %H:%M}", "game": f"{e['homeTeamName']} v {e['awayTeamName']}", "league": lg, "eventId": e["eventId"], "specifier": ""}
    if fair[fav] >= 0.78 and x[fav][0] >= 1.20:
        legs.append({**base, "rule": "FAV 86%/394", "est": 0.86, "pick": f"{fav} win", "marketId": "1", "outcomeId": x[fav][1], "now": x[fav][0], "p": fair[fav]})
        continue
    dc = mk.get("10", {})
    want = "Home or Draw" if fav == "Home" else "Draw or Away"
    if dc and want in dc:
        t2 = sum(1 / v[0] for v in dc.values()) / 2  # DC outcomes each count every result twice
        p = (1 / dc[want][0]) / t2
        if p >= 0.80 and dc[want][0] >= 1.20:
            legs.append({**base, "rule": "DC 83%/242", "est": 0.83, "pick": want, "marketId": "10", "outcomeId": dc[want][1], "now": dc[want][0], "p": p})
print(f"{len(evs)} SportyBet football games | {len(legs)} Tier 1 favourite legs up to {TO}")

keys, cache, ok = apif_keys(), {}, []
for r in sorted(legs, key=lambda r: r["ko"]):
    day = r["ko"][:10]
    if day not in cache:
        cache[day] = apif_fixtures(day, keys) or []
    h, a = r["game"].split(" v ", 1)
    f = max(cache[day], key=lambda f: sim(h, f["teams"]["home"]["name"]) + sim(a, f["teams"]["away"]["name"]), default=None)
    s = f and sim(h, f["teams"]["home"]["name"]) + sim(a, f["teams"]["away"]["name"])
    if f and s >= 1.2 and f["fixture"]["status"]["short"] == "NS":
        r["vet"] = f"API-Football: {f['league']['name']}"; ok.append(r)
    else:
        print("  not vetted:", r["game"], "|", r["league"])
for r in ok:
    print(f"  {r['ko'][5:]} {r['game'][:40]:<40} {r['league'][:30]:<30} | {r['pick']:<13} @{r['now']:.2f} fair {r['p']:.0%} | {r['rule']} | {r['vet'][:34]}")
odds = math.prod(r["now"] for r in ok)
print(f"\n{len(ok)} vetted legs | odds {odds:,.1f} | 500 -> {500 * odds:,.0f}")
code = None
if ok and "--book" in sys.argv:
    code = book(ok)[0]; print("BOOKED", code)
json.dump({"code": code, "legs": ok}, open(f"reports/fav_t1_{dt.date.today()}.json", "w"), indent=1)
