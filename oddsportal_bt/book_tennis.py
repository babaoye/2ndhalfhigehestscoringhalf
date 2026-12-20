"""Book tennis legs from tennis_picks json (share codes only). Vets each match against Sportradar match_info."""
import datetime as dt, json, sys, time
from book_batch import price_now, book
from fb_stats_picks import sr
from book_favs import sim

src = sys.argv[1]
cut = (dt.datetime.now() + dt.timedelta(minutes=30)).strftime("%Y-%m-%d %H:%M")
ok = []
for r in json.load(open(src)):
    if r["ko"] < cut:
        print("too soon:", r["game"]); continue
    r["now"] = price_now(r)
    if not r["now"]:
        print("price gone:", r["game"]); continue
    mi = ((sr(f"match_info/{r['eventId'].split(':')[-1]}", None) or {}).get("data") or {}).get("match") or {}
    h, a = r["game"].split(" v ", 1)
    t = mi.get("teams") or {}
    s = sim(h, (t.get("home") or {}).get("name", "")) + sim(a, (t.get("away") or {}).get("name", ""))
    st = (mi.get("status") or {}).get("name") if isinstance(mi.get("status"), dict) else mi.get("status")
    if s < 1.6 or mi.get("canceled") or mi.get("result", {}).get("winner"):
        print("vet FAIL:", r["game"], s, t and (t.get("home") or {}).get("name"), st); continue
    r["vet"] = f"OK Sportradar {(mi.get('time') or {}).get('time')} CET, {st}"
    ok.append(r); time.sleep(1)
ok.sort(key=lambda r: r["ko"])
T = {"all": book(ok)}
for i in range(0, len(ok), 4):
    T[f"T{i // 4 + 1}"] = book(ok[i:i + 4]); time.sleep(1)
print(T)
for i, r in enumerate(ok, 1):
    print(f"{i:2d} {r['ko'][5:]} {r['game'][:42]:<42} | {r['lg'][:28]:<28} | {r['pick']:<11} @{r['now']:.2f} | {r['vet']}")
json.dump({"tickets": T, "legs": ok}, open(f"reports/booked_tennis_{dt.date.today()}.json", "w"), indent=1)
