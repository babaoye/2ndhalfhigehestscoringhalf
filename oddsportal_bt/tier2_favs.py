"""TIER 2 favourites (wider, ~break-even in the 4-season test: 81% won, -2% at average price).

Leagues = every league The Odds API covers (minus cups and the excluded Eredivisie/Bundesliga/Ligue 1/Belgium).
Favourite chance = Pinnacle de-vigged (else median of all books de-vigged), 70-90%.
Bet only if SportyBet's price >= the bookmaker average. Skips games already booked (reports/booked_*.json, tracker).

  python tier2_favs.py --to 2026-12-07 [--book]
"""
import argparse, csv, datetime as dt, json, re, ssl, statistics, time, urllib.request
from pathlib import Path

import certifi
from book_favs import sporty_events, http, sim, LAGOS, apif_keys, apif_fixtures

HERE = Path(__file__).parent
SKIP_KEYS = re.compile(r"cup|copa|coppa|fa_cup|nations|bundesliga$|germany_bundesliga$|eredivisie|ligue_one|belgium")
CTX = ssl.create_default_context(cafile=certifi.where())


def odds_api(path, key):
    r = urllib.request.urlopen(f"https://api.the-odds-api.com/v4{path}{'&' if '?' in path else '?'}apiKey={key}", context=CTX, timeout=30)
    return json.loads(r.read()), r.headers.get("x-requests-remaining")


def devig(o):
    inv = [1 / x for x in o]
    s = sum(inv)
    return [x / s for x in inv]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--to", default=str(dt.date.today() + dt.timedelta(days=4)))
    ap.add_argument("--book", action="store_true")
    a = ap.parse_args()
    key = re.search(r"ODDS_API_KEY\s*=\s*(\S+)", (HERE.parent / ".env").read_text()).group(1).strip("\"'")
    end = dt.datetime.combine(dt.date.fromisoformat(a.to), dt.time(23, 59), LAGOS)
    now = dt.datetime.now(LAGOS) + dt.timedelta(minutes=30)
    sports, rem = odds_api("/sports/", key)
    leagues = [s["key"] for s in sports if s["group"] == "Soccer" and s["active"] and not SKIP_KEYS.search(s["key"])]
    print(f"{len(leagues)} Odds API leagues")
    cands = []
    for lk in leagues:
        try:
            games, rem = odds_api(f"/sports/{lk}/odds/?regions=eu,uk&markets=h2h&oddsFormat=decimal", key)
        except Exception as e:
            print("  skip", lk, e); continue
        for g in games:
            ko = dt.datetime.fromisoformat(g["commence_time"].replace("Z", "+00:00")).astimezone(LAGOS)
            if not now <= ko <= end:
                continue
            books = {}
            for b in g.get("bookmakers") or []:
                m = next((m for m in b["markets"] if m["key"] == "h2h"), None)
                if not m:
                    continue
                o = {x["name"]: x["price"] for x in m["outcomes"]}
                if g["home_team"] in o and g["away_team"] in o and "Draw" in o:
                    books[b["key"]] = [o[g["home_team"]], o["Draw"], o[g["away_team"]]]
            if len(books) < 5:
                continue
            fair = devig(books["pinnacle"]) if "pinnacle" in books else [statistics.median(devig(v)[i] for v in books.values()) for i in range(3)]
            src = "Pinnacle" if "pinnacle" in books else "median"
            for side, i in (("home", 0), ("away", 2)):
                if 0.70 <= fair[i] <= 0.90:
                    cands.append({"ko": ko, "lg": lk, "home": g["home_team"], "away": g["away_team"], "side": side, "p": fair[i], "src": src,
                                  "avg": statistics.mean(v[i] for v in books.values()), "nb": len(books)})
    print(f"{len(cands)} favourites at 70-90% (Odds API credits left: {rem})\n")
    booked = set()
    for f in [f for f in (HERE / "reports").glob("booked_*.json") if "hsh" not in f.name and "bk" not in f.name]:
        try:
            booked |= set(re.findall(r"sr:match:\d+", f.read_text()))
        except Exception:
            pass
    evs = sporty_events()
    keys, fx, legs = apif_keys(), {}, []
    for c in sorted(cands, key=lambda c: c["ko"]):
        ts = c["ko"].timestamp()
        near = [e for e in evs if abs(e.get("estimateStartTime", 0) / 1000 - ts) <= 3 * 3600]
        best = max(near, key=lambda e: sim(c["home"], e.get("homeTeamName")) + sim(c["away"], e.get("awayTeamName")), default=None)
        tag = f"{c['ko']:%a %d %H:%M} {c['lg'].replace('soccer_', ''):<26} {c['home']} v {c['away']} -> {c[c['side']]} ({c['p']:.0%} {c['src']}, avg {c['avg']:.2f})"
        if not best or sim(c["home"], best.get("homeTeamName")) + sim(c["away"], best.get("awayTeamName")) < 1.3:
            print("  NOT ON SPORTYBET ", tag); continue
        if best["eventId"] in booked:
            print("  already booked   ", tag); continue
        m1 = next((m for m in best.get("markets") or [] if str(m.get("id")) == "1"), None)
        oc = m1 and next((o for o in m1.get("outcomes") or [] if str(o.get("id")) == ("1" if c["side"] == "home" else "3")), None)
        if not oc:
            print("  NO PRICE         ", tag); continue
        odds = float(oc["odds"])
        if odds < c["avg"] - 0.005:
            print(f"  PRICE TOO LOW {odds:.2f} ", tag); continue
        day = f"{c['ko']:%Y-%m-%d}"
        if day not in fx:
            fx[day] = apif_fixtures(day, keys)
        vet = "pending (outside free window)"
        if fx[day] is not None:
            f = max(fx[day], key=lambda f: sim(c["home"], f["teams"]["home"]["name"]) + sim(c["away"], f["teams"]["away"]["name"]), default=None)
            s = f and sim(c["home"], f["teams"]["home"]["name"]) + sim(c["away"], f["teams"]["away"]["name"])
            vet = (f"OK {f['league']['name']}" if f["fixture"]["status"]["short"] == "NS" else "FAIL started") if s and s >= 1.3 else "FAIL not in API-Football"
        if vet.startswith("FAIL"):
            print(f"  {vet} ", tag); continue
        print(f"  OK @ {odds:.2f}  ", tag, "|", vet)
        legs.append({**c, "ko": f"{c['ko']:%Y-%m-%d %H:%M}", "game": f"{best['homeTeamName']} v {best['awayTeamName']}",
                     "pick": best["homeTeamName"] if c["side"] == "home" else best["awayTeamName"], "odds": odds, "vet": vet,
                     "sel": {"eventId": best["eventId"], "marketId": "1", "specifier": "", "outcomeId": oc["id"]}})
    print(f"\n{len(legs)} Tier 2 legs")
    out = {"legs": legs, "tickets": []}
    if a.book and legs:
        groups = [("ALL", legs)] + [(f"T{i // 4 + 1}", legs[i:i + 4]) for i in range(0, len(legs), 4)]
        for name, L in groups:
            d = http("https://www.sportybet.com/api/ng/orders/share", data=json.dumps({"selections": [l["sel"] for l in L]}).encode())
            o = 1.0
            for l in L:
                o *= l["odds"]
            out["tickets"].append({"ticket": name, "code": (d.get("data") or {}).get("shareCode"), "odds": round(o, 2), "n": len(L)})
            print(name, out["tickets"][-1])
            time.sleep(1)
    (HERE / "reports" / f"tier2_{dt.datetime.now():%Y-%m-%d_%H%M}.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
