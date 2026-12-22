"""Split a booked ticket into smaller sections (user 2026-12-20: "break them in sections, don't add the games already running").
Takes the legs of one ticket file, keeps only games that have not started (kick-off > now + 10 min) on --day,
rechecks every price, and books sections of --size legs in kick-off order. Same tier only (no mixing).

python split_ticket.py reports/tier2_ticket_2026-12-20.json [--day 2026-12-20] [--size 6] [--book]
-> reports/tier2_sections_{day}.json  {"codes": [...], "sections": [{code, odds, legs}], "from": old code}
"""
import argparse, datetime as dt, json, math, time
from book_batch import book, price_now

ap = argparse.ArgumentParser()
ap.add_argument("ticket"); ap.add_argument("--day", default=str(dt.date.today()))
ap.add_argument("--size", type=int, default=6); ap.add_argument("--min-price", type=float, default=1.15)
ap.add_argument("--book", action="store_true"); ap.add_argument("--to", help="last kick-off date (default: --day only)")
ap.add_argument("--by-est", action="store_true", help="order by backtest win rate (highest first) instead of kick-off")
ap.add_argument("--by-sport", action="store_true", help="one section per sport instead of --size chunks")
ap.add_argument("--name", default="sections", help="output file tier{N}_{name}_{day}.json")
a = ap.parse_args()

t = json.load(open(a.ticket))
cut = (dt.datetime.now() + dt.timedelta(minutes=10)).strftime("%Y-%m-%d %H:%M")
legs = sorted((r for r in t["legs"] if a.day <= r["ko"][:10] <= (a.to or a.day) and r["ko"] > cut), key=lambda r: r["ko"])
print(f"{t.get('code')}: {len(t['legs'])} legs, {len(legs)} on {a.day}..{a.to or a.day} not started")
ok = []
for r in legs:
    now = price_now(r); time.sleep(0.3)
    if not now or now < a.min_price:
        print("  dropped (price gone/low):", r["game"], r["pick"], now); continue
    r["now"] = now; ok.append(r)

tiers = {r["tier"] for r in ok}
assert len(tiers) <= 1, f"mixed tiers {tiers}"
if a.by_est:
    ok.sort(key=lambda r: (-r["est"], r["ko"]))
if a.by_sport:  # user 2026-12-22: one ticket per sport (football, hockey, tennis, darts ...)
    sport = lambda r: r.get("sport") or r["type"].split()[0]
    by = [[r for r in ok if sport(r) == s] for s in sorted({sport(r) for r in ok})]
    sections = [g[i:i + 50] for g in by for i in range(0, len(g), 50)]  # SportyBet: max 50 selections per ticket
else:
    sections = [ok[i:i + a.size] for i in range(0, len(ok), a.size)]
out = []
for i, s in enumerate(sections, 1):
    odds, ch = math.prod(r["now"] for r in s), math.prod(r["est"] for r in s)
    code = book(s)[0] if a.book else None
    print(f"\nSection {i}: {len(s)} legs | odds {odds:.2f} | 500 -> {500 * odds:,.0f} | all win ~{ch:.0%} | {code or 'not booked'}")
    for r in s:
        print(f"  {r['ko'][11:]} {r['game'][:38]:<38} | {(r.get('market') or '')[:30]:<30} {r['pick'][:14]:<14} @{r['now']:.2f} est {r['est']:.0%}")
    out.append({"code": code, "odds": odds, "legs": s})
tier = next(iter(tiers), 2)
if a.book:
    f = f"reports/tier{tier}_{a.name}_{a.day}.json"
    json.dump({"codes": [s["code"] for s in out], "from": t.get("code"), "sections": out,
               "legs": [r for s in out for r in s["legs"]]}, open(f, "w"), indent=1)
    print("\nsaved", f)
