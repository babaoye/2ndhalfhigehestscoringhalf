"""Status of every leg in a day's tier tickets: settled result, live score, or not started.

  python tier_status.py [DATE=today]
"""
import csv, datetime as dt, json, subprocess, sys, time
from book_favs import http

D = sys.argv[1] if len(sys.argv) > 1 else str(dt.date.today())
subprocess.run([sys.executable, "track.py", "settle"], cwd="../tracking", capture_output=True)
R = {(r["eventId"], r["outcomeId"], r["marketId"], r["specifier"]): r["result"]
     for r in csv.DictReader(open("../tracking/picks_log.csv", encoding="utf-8"))}
live = {}
for sid in (1, 2, 4, 5, 12):
    try:
        d = http(f"https://www.sportybet.com/api/ng/factsCenter/liveOrPrematchEvents?sportId=sr:sport:{sid}&_t={int(time.time() * 1000)}")
        live.update({e["eventId"]: e for t in d["data"] for e in t["events"]})
    except Exception:
        pass
now = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
T = json.load(open(f"reports/booked_tiers_{D}.json"))
print(now)
for k in ("tier1", "tier2", "tier3", "tier4"):
    if k not in T: continue
    L, out, W, Lo = T[k]["legs"], [], 0, 0
    for x in L:
        r = R.get((x["eventId"], x["outcomeId"], x["marketId"], x["specifier"]), "")
        e = live.get(x["eventId"])
        st = r or (f"LIVE {e.get('setScore')} {e.get('matchStatus')} {e.get('playedSeconds') or ''}".strip() if e and e.get("status") == 1
                   else "not started" if x["ko"] > now else "finished, awaiting result")
        W += r == "WON"; Lo += r == "LOST"
        out.append(f"  {st:<34} {x['ko'][5:]} {x['game'][:42]:<42} | {(x.get('market') or '').replace(' (incl. overtime)', '')[:32]:<32} {x['pick']:<12} @{x['now']}")
    state = "TICKET WON" if W == len(L) else "LOST" if Lo else "ALIVE"
    print(f"\n{k.upper()} {T[k]['code']}: won {W} lost {Lo} open {len(L) - W - Lo} -> {state}")
    print("\n".join(out))
