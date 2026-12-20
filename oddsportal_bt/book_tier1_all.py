"""Combined Tier 1 ticket (user request 2026-12-20: "book all tier 1 games now"): the legs of the current combined
Tier 1 ticket (reports/tier1_all_{D}.json, still valid and not started) + the new Tier 1 legs from longshot.py --tier=1
(reports/tier1_ticket_{D}.json). Every price is rechecked on SportyBet; a leg that is suspended, started, or now priced
under 1.20 is dropped. No game twice. Writes reports/tier1_all_{D}.json (the old one is kept as tier1_all_{D}_<code>.json).

  python book_tier1_all.py [--book]
"""
import datetime as dt, json, math, shutil, sys, time
from pathlib import Path
from book_batch import price_now, book

D = str(dt.date.today())
R = Path("reports")
old = json.load(open(R / f"tier1_all_{D}.json"))
new = json.load(open(R / f"tier1_ticket_{D}.json"))
now_ko = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
legs, seen = [], set()
# --extra FILE: also take that ticket's legs not already included, with NO 1.20 floor (user override 2026-12-20:
# "the 3 that fell below, book them" - Sunderland +1.5, Torino 2H U1.5, OFI 2H U2.5 from M8GP8S)
extra = json.load(open(sys.argv[sys.argv.index("--extra") + 1]))["legs"] if "--extra" in sys.argv else []
for r in [dict(x, _x=0) for x in old["legs"] + new["legs"]] + [dict(x, _x=1) for x in extra]:
    if r["eventId"] in seen or r["ko"] <= now_ko:
        continue
    p = price_now(r)
    if not p or (p < 1.20 and not r.pop("_x")):  # user rule: Tier 1 legs priced 1.20+ (waived for --extra legs)
        print(f"  DROP {r['ko'][5:]} {r['game'][:40]} {r['pick']}: price now {p}")
        continue
    r.pop("_x", None); seen.add(r["eventId"]); legs.append({**r, "now": p})
legs.sort(key=lambda r: r["ko"])
odds = math.prod(r["now"] for r in legs)
pe = math.prod(r.get("est") or 0.84 for r in legs)
print(f"{len(legs)} Tier 1 legs ({len(old['legs'])} from {old['code']} + {len(new['legs'])} new) | odds {odds:,.2f} | "
      f"our chance ~1 in {1 / pe:,.0f} | SportyBet-implied 1 in {odds:,.0f}")
for r in legs:
    print(f"  {r['ko'][5:]} {r['game'][:40]:40} | {(r.get('market') or '')[:34]:34} {r['pick'][:11]:11} @{r['now']:.2f} | {(r.get('type') or '')[:30]} est {r.get('est') or 0.84:.0%}")
if "--book" in sys.argv:
    code = book(legs)[0]
    print("BOOKED", code)
    if code:
        shutil.copy(R / f"tier1_all_{D}.json", R / f"tier1_all_{D}_{old['code']}.json")
        (R / f"tier1_all_{D}.json").write_text(json.dumps({"code": code, "odds": odds, "replaces": old["code"], "legs": legs}, indent=1))
