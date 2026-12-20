"""Book the vetted best-of-best rugby legs (share codes only, no money). Vets with API-Rugby."""
import json, time
from book_favs import http, apif_keys, sim
from book_batch import price_now, book

KEEP = ["Lions v Bulls", "Stade Toulousain", "The Sharks", "Castres", "Rugby Club Vannes", "Glasgow", "Zebre", "Section Paloise", "Sale Sharks"]


def rugby_games(day, keys):
    for k in keys:
        try:
            d = http(f"https://v1.rugby.api-sports.io/games?date={day}&timezone=Africa/Lagos", headers={"x-apisports-key": k, "Accept": "application/json"})
        except Exception:
            continue
        if not d.get("errors"):
            return d.get("response") or []
    return []


L = [r for r in json.load(open("reports/rugby_picks_2026-12-05.json")) if any(r["game"].startswith(k) for k in KEEP)]
keys, cache, ok = apif_keys(), {}, []
for r in L:
    r["now"] = price_now(r)
    if not r["now"]:
        print("price gone:", r["game"]); continue
    day = r["ko"][:10]
    cache.setdefault(day, rugby_games(day, keys))
    h, a = r["game"].split(" v ", 1)
    G = cache[day]
    f = max(G, key=lambda f: sim(h, f["teams"]["home"]["name"]) + sim(a, f["teams"]["away"]["name"]), default=None)
    s = f and sim(h, f["teams"]["home"]["name"]) + sim(a, f["teams"]["away"]["name"])
    if not (s and s >= 1.0 and f["status"]["short"] == "NS"):
        print("vet FAIL:", r["game"], "|", f and f["teams"]["home"]["name"], "v", f and f["teams"]["away"]["name"], f and f["status"]["short"], s); continue
    r["vet"] = f"OK {f['league']['name']} {f['date'][11:16]}"
    ok.append(r); time.sleep(1)
ok.sort(key=lambda r: r["ko"])
T = {"all": book(ok)}
for i in range(0, len(ok), 4):
    T[f"T{i // 4 + 1}"] = book(ok[i:i + 4]); time.sleep(1)
print(T)
for i, r in enumerate(ok, 1):
    print(f"{i:2d} {r['ko'][5:]} {r['game'][:40]:<40} | {r['pick']:<11} @{r['now']:.2f} | model {r['model']:.0%} book {r['book']:.0%} | {r['vet']}")
json.dump({"tickets": T, "legs": ok}, open("reports/booked_rugby_2026-12-05.json", "w"), indent=1)
