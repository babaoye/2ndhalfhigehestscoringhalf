"""Sunday 2026-12-06 card from the tiers that have actually been winning (share codes only, no money).
hockey Unders (8/8), rugby Unders (5/6), tennis Unders, basketball FT team totals (21/26), Tier 2 favourites (6/6).
Every leg: price recheck, then vet (API-Hockey / API-Rugby / API-Basketball / Sportradar for tennis; Tier 2 already API-Football vetted)."""
import datetime as dt, json, time
from book_favs import http, apif_keys, sim
from book_batch import price_now, book
from bb_picks import apib_games
from fb_stats_picks import sr

keys = apif_keys(); R = "reports/"
cut = (dt.datetime.now() + dt.timedelta(minutes=30)).strftime("%Y-%m-%d %H:%M")


def api_games(host, day):
    for k in keys:
        try:
            d = http(f"https://{host}/games?date={day}&timezone=Africa/Lagos", headers={"x-apisports-key": k, "Accept": "application/json"})
        except Exception:
            continue
        if not d.get("errors"):
            return d.get("response") or []
    return []


legs = []
for r in json.load(open(R + "hockey_picks_2026-12-06.json")):
    if r["pick"].startswith("Under") and r["model"] >= 0.76:
        legs.append({**r, "sport": "hockey", "tier": "HOCKEY"})
for r in json.load(open(R + "rugby_picks_2026-12-06.json")):
    if r["pick"].startswith("Under") and not r["game"].startswith("Sale"):  # Sale v Exeter already booked yesterday
        legs.append({**r, "sport": "rugby", "tier": "RUGBY"})
for r in json.load(open(R + "tennis_picks_2026-12-06.json")):
    legs.append({**r, "sport": "tennis", "tier": "TENNIS"})
for r in json.load(open(R + "bk_points20_2026-12-06.json")):
    if not r["market"].lower().startswith("1st") and not r["market"].startswith("Over/Under"):
        legs.append({**r, "sport": "basketball", "tier": "BKPTS"})
for l in json.load(open(R + "tier2_2026-12-06_1049.json"))["legs"]:
    legs.append({**l["sel"], "ko": l["ko"], "game": l["game"], "pick": l["pick"] + " to win", "lg": l["lg"], "model": l["p"], "book": 1 / l["odds"],
                 "sport": "football", "tier": "TIER2", "vetdone": l["vet"]})

cache, ok = {}, []
for r in sorted(legs, key=lambda r: r["ko"]):
    if r["ko"] < cut:
        print("too soon:", r["game"]); continue
    r["now"] = price_now(r)
    if not r["now"]:
        print("price gone:", r["game"]); continue
    h, a = r["game"].split(" v ", 1); day = r["ko"][:10]
    if r["sport"] == "football":
        r["vet"] = r["vetdone"]
    elif r["sport"] == "tennis":
        mi = ((sr(f"match_info/{r['eventId'].split(':')[-1]}", None) or {}).get("data") or {}).get("match") or {}
        t = mi.get("teams") or {}
        s = sim(h, (t.get("home") or {}).get("name", "")) + sim(a, (t.get("away") or {}).get("name", ""))
        r["vet"] = "OK Sportradar" if s >= 1.6 and not (mi.get("result") or {}).get("winner") else f"FAIL {s:.2f}"
    else:
        k = (r["sport"], day)
        if k not in cache:
            cache[k] = apib_games(day, keys) if r["sport"] == "basketball" else api_games(f"v1.{r['sport']}.api-sports.io", day)
        G = cache[k] or []
        f = max(G, key=lambda f: sim(h, f["teams"]["home"]["name"]) + sim(a, f["teams"]["away"]["name"]), default=None)
        s = f and sim(h, f["teams"]["home"]["name"]) + sim(a, f["teams"]["away"]["name"])
        r["vet"] = f"OK {f['league']['name']}" if s and s >= 1.0 and f["status"]["short"] == "NS" else \
            f"FAIL best={f and f['teams']['home']['name']} v {f and f['teams']['away']['name']} {f and f['status']['short']} {s}"
    if r["vet"].startswith("FAIL"):
        print("vet", r["vet"], "|", r["game"]); continue
    ok.append(r); time.sleep(1)

T = {"all": book(ok)}
for i in range(0, len(ok), 4):
    T[f"T{i // 4 + 1}"] = book(ok[i:i + 4]); time.sleep(1)
print(T)
for i, r in enumerate(ok, 1):
    print(f"{i:2d} {r['ko'][5:]} {r['tier']:<7}{r['game'][:40]:<40} | {r['pick'][:30]:<30} @{r['now']:.2f} | model {r['model']:.0%} | {r['vet'][:30]}")
json.dump({"tickets": T, "legs": ok}, open(R + "booked_today_2026-12-06.json", "w"), indent=1)
