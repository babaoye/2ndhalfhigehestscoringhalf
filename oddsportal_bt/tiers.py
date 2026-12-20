"""Split a day's qualifying legs into quality tiers by FIXED thresholds (user rule 2026-12-18):
a leg's tier depends only on its own quality, never on how many legs a tier needs; legs below Tier 4 are dropped.

Quality = our tracker's real record for the leg TYPE (validate_legs.typ), shrunk toward the model chance (capped 80%):
    est = (wins + K * min(model, 0.80)) / (settled + K),  K = 6
Tier needs (est AND enough settled legs of that type, so 3/3 records can't look like bankers):
    Tier 1: est >= 0.82, settled >= 8      Tier 2: est >= 0.78, settled >= 8
    Tier 3: est >= 0.74, settled >= 3      Tier 4: est >= 0.70, settled >= 3      else: not booked

  python tiers.py [DATE=today] [--book]
"""
import csv, datetime as dt, json, math, re, sys, time
from collections import defaultdict

D = next((a for a in sys.argv[1:] if not a.startswith("-")), str(dt.date.today()))
BOOK = "--book" in sys.argv
K = 6
TIERS = [(1, 0.82, 8), (2, 0.78, 8), (3, 0.74, 3), (4, 0.70, 3)]

src = open("validate_legs.py", encoding="utf-8").read()
exec(src[src.index("def typ("):src.index("def record(")])  # typ() + TR (settled tracker legs)
rec = defaultdict(lambda: [0, 0])
for t, o, w in TR:
    rec[t][0] += w; rec[t][1] += 1

BIG = set()  # leg types validated on thousands of past games (football-data, NHL / European hockey, tennis)
for f in ("fd_calib.json", "nhl_calib.json", "euhockey_calib.json"):
    try:
        BIG |= {k for k, v in json.load(open(f"reports/{f}")).items() if isinstance(v, dict) and sum(x[1] for x in v.values() if isinstance(x, list) and len(x) == 2) >= 200}
    except FileNotFoundError:
        pass
cut = (dt.datetime.now() + dt.timedelta(minutes=20)).strftime("%Y-%m-%d %H:%M")
legs = [r for r in json.load(open(f"reports/booked_jackpot_{D}.json"))["all"] if r["ko"] >= cut]
tiers, dropped = defaultdict(list), []
for r in legs:
    t = typ(r["market"] + " - " + r["pick"] if r.get("market") else r["pick"], r.get("league", ""), r["sport"])
    w, n = rec[t]
    r["type"], r["rec"], r["n"] = t, f"{w}/{n}", n
    r["est"] = (w + K * min(r["p"], 0.80)) / (n + K)
    tier = next((k for k, lo, nmin in TIERS if r["est"] >= lo and n >= nmin), None)
    if tier == 1 and t not in BIG:  # rule 2026-12-19 (Osasuna 1H bookings): Tier 1 needs a large-sample backtest, not just our tracker
        tier = 2
    (tiers[tier] if tier else dropped).append(r)

out = {}
for k, lo, nmin in TIERS:
    T = sorted(tiers[k], key=lambda r: r["ko"])
    if not T:
        print(f"\n=== TIER {k}: no legs good enough"); continue
    odds = math.prod(r["now"] for r in T); ch = math.prod(r["est"] for r in T)
    code = None
    if BOOK:
        from book_batch import book
        code = book(T)[0]; time.sleep(1)
    out[f"tier{k}"] = {"code": code, "odds": odds, "legs": T}
    print(f"\n=== TIER {k} (est >= {lo:.0%}, record n >= {nmin}): {code} | {len(T)} legs | odds {odds:,.1f} | 500 -> {500 * odds:,.0f} | all win ~1 in {1 / ch:,.0f}")
    for r in T:
        print(f"  {r['ko'][5:]} {r['game'][:36]:<36} | {(r.get('market') or '')[:30]:<30} {r['pick'][:12]:<12} @{r['now']:.2f} | {r['type']:<28} {r['rec']:>6} est {r['est']:.0%}")
print(f"\n=== NOT BOOKED (below Tier 4): {len(dropped)} legs")
for r in sorted(dropped, key=lambda r: r["est"]):
    print(f"  {r['game'][:36]:<36} | {r['pick'][:14]:<14} @{r['now']:.2f} | {r['type']:<28} {r['rec']:>6} est {r['est']:.0%}")
json.dump({**out, "dropped": dropped}, open(f"reports/booked_tiers_{D}.json", "w"), indent=1)
