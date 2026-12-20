"""Football favourite rule straight from API-Football: games + odds (Pinnacle = sharp price, plus the
bookmaker average) for today/tomorrow (free plan date window), matched on SportyBet with the price check.

Rule (held over 4 seasons): back the match favourite when its SHARP chance is 70-90%, only in leagues
the backtest covered, only if SportyBet's price >= the bookmaker average.

  python apif_picks.py 2026-11-13 2026-11-14          # dry run
  python apif_picks.py 2026-11-13 2026-11-14 --book   # also create a SportyBet code (no money placed)
"""
import argparse, json, time
from datetime import datetime
from pathlib import Path

from book_favs import http, apif_keys, sporty_events, sim, LAGOS

HERE = Path(__file__).parent
API = "https://v3.football.api-sports.io"
# API-Football league ids of the competitions in the backtest (AFCON qualifiers left out: the rule lost there)
TESTED = {39: "Premier League", 140: "LaLiga", 135: "Serie A", 78: "Bundesliga", 61: "Ligue 1", 88: "Eredivisie",
          94: "Liga Portugal", 144: "Belgian Pro League", 203: "Super Lig", 179: "Scottish Premiership",
          2: "Champions League", 3: "Europa League", 40: "Championship", 41: "League One", 42: "League Two",
          141: "LaLiga2", 136: "Serie B", 79: "2. Bundesliga", 62: "Ligue 2", 89: "Eerste Divisie",
          95: "Liga Portugal 2", 218: "Austrian Bundesliga", 207: "Swiss Super League", 119: "Danish Superliga",
          98: "J1 League", 99: "J2 League", 253: "MLS", 71: "Brazil Serie A", 128: "Argentina Liga Profesional",
          399: "NPFL", 143: "Copa del Rey", 5: "Nations League"}
SHARP_BOOKS = [4, 3]  # Pinnacle, then Betfair


_last = [0.0]
CACHE = HERE / "cache" / "apif"


def get(path, key, cache_mins=0):
    """Paced to the free plan's 10 calls/minute; optional on-disk cache so reruns cost no quota."""
    cf = CACHE / (path.strip("/").replace("/", "-").replace("?", "_").replace("&", "_").replace("=", "-") + ".json")
    if cache_mins and cf.exists() and time.time() - cf.stat().st_mtime < cache_mins * 60:
        return json.loads(cf.read_text())
    for attempt in range(4):
        time.sleep(max(0, 6.5 - (time.time() - _last[0])))
        _last[0] = time.time()
        try:
            d = http(API + path, headers={"x-apisports-key": key, "Accept": "application/json"}, tries=1)
        except Exception as e:
            if "429" in str(e):
                time.sleep(30); continue
            raise
        err = d.get("errors")
        if err and "rateLimit" in str(err):
            time.sleep(30); continue
        if err:
            raise RuntimeError(f"{path}: {err}")
        if cache_mins:
            CACHE.mkdir(parents=True, exist_ok=True); cf.write_text(json.dumps(d))
        return d
    raise RuntimeError(f"{path}: rate limited")


def odds_for(fids, key):
    """One call per fixture (the free plan only serves 3 pages of the by-date odds list)."""
    out = {}
    for fid in fids:
        try:
            r = (get(f"/odds?fixture={fid}", key, cache_mins=90).get("response") or [])
        except Exception as e:
            print(f"  odds failed for fixture {fid}: {e}")
            continue
        if r:
            out[fid] = r[0]
    return out


def x12(bookmaker):
    for b in bookmaker.get("bets") or []:
        if b.get("id") == 1:
            v = {x["value"]: float(x["odd"]) for x in b.get("values") or []}
            if all(k in v and v[k] > 1 for k in ("Home", "Draw", "Away")):
                return [v["Home"], v["Draw"], v["Away"]]
    return None


def fair(o):
    inv = [1 / x for x in o]
    return [i / sum(inv) for i in inv]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("days", nargs="+")
    ap.add_argument("--book", action="store_true")
    a = ap.parse_args()
    key = apif_keys()[0]
    now = time.time()

    found = []
    for day in a.days:
        fx = {f["fixture"]["id"]: f for f in get(f"/fixtures?date={day}&timezone=Africa/Lagos", key, cache_mins=20)["response"]}
        fids = [i for i, f in fx.items() if f["league"]["id"] in TESTED and f["fixture"]["status"]["short"] == "NS"
                and f["fixture"]["timestamp"] >= now + 600]
        od = odds_for(fids, key)
        print(f"{day}: {len(fx)} fixtures, {len(od)} with odds in backtested competitions")
        for fid, r in od.items():
            f = fx.get(fid)
            if not f or f["fixture"]["status"]["short"] != "NS" or f["fixture"]["timestamp"] < now + 600:
                continue
            books = {b["id"]: x12(b) for b in r["bookmakers"]}
            books = {k: v for k, v in books.items() if v}
            sharp = next((books[b] for b in SHARP_BOOKS if b in books), None)
            if not sharp or len(books) < 3:
                continue
            p = fair(sharp)
            side = 0 if p[0] >= p[2] else 2
            if 0.70 <= p[side] <= 0.90:
                avg = sum(v[side] for v in books.values()) / len(books)
                found.append({"f": f, "side": side, "p": p[side], "avg": avg, "n": len(books),
                              "src": "Pinnacle" if 4 in books else "Betfair"})

    found.sort(key=lambda g: g["f"]["fixture"]["timestamp"])
    print(f"\n{len(found)} favourites at 70-90% (sharp) in backtested competitions\n")
    evs = sporty_events()
    legs = []
    for g in found:
        f = g["f"]; t = f["fixture"]["timestamp"]
        home, away = f["teams"]["home"]["name"], f["teams"]["away"]["name"]
        pick = home if g["side"] == 0 else away
        ko = datetime.fromtimestamp(t, LAGOS)
        tag = (f"{ko:%a %d %H:%M} {TESTED[f['league']['id']]} | {home} v {away} -> {pick} "
               f"({g['p']:.0%} {g['src']}, avg {g['avg']:.2f} over {g['n']} books)")
        near = [e for e in evs if abs(e.get("estimateStartTime", 0) / 1000 - t) <= 3 * 3600]
        best = max(near, key=lambda e: sim(home, e.get("homeTeamName")) + sim(away, e.get("awayTeamName")), default=None)
        if not best or sim(home, best.get("homeTeamName")) + sim(away, best.get("awayTeamName")) < 1.4:
            print(f"  NOT ON SPORTYBET  {tag}"); continue
        m1 = next((m for m in best.get("markets") or [] if str(m.get("id")) == "1"), None)
        want = "1" if g["side"] == 0 else "3"
        oc = m1 and next((o for o in m1.get("outcomes") or [] if str(o.get("id")) == want), None)
        if not oc:
            print(f"  NO 1X2 PRICE      {tag}"); continue
        odds = float(oc["odds"])
        ok = odds >= g["avg"] - 0.005
        print(f"  {'OK  ' if ok else 'SKIP'} {tag} | SportyBet {best['homeTeamName']} v {best['awayTeamName']} "
              f"[{best['_tour']}] @ {odds:.2f}{'' if ok else ' (below average: no edge)'}")
        if ok:
            legs.append({"ko": f"{ko:%Y-%m-%d %H:%M}", "comp": TESTED[f["league"]["id"]], "game": f"{best['homeTeamName']} v {best['awayTeamName']}",
                         "pick": best["homeTeamName"] if g["side"] == 0 else best["awayTeamName"], "odds": odds, "p": g["p"],
                         "apif_fixture": f["fixture"]["id"],
                         "sel": {"eventId": best["eventId"], "marketId": "1", "specifier": "", "outcomeId": want}})

    booked = set()
    for fn in (HERE / "reports").glob("booked_*.json"):
        for tk in json.loads(fn.read_text()):
            booked |= {l["sel"]["eventId"] for l in tk["legs"]}
    for l in [l for l in legs if l["sel"]["eventId"] in booked]:
        print(f"  already booked earlier: {l['game']} -> {l['pick']}")
    legs = [l for l in legs if l["sel"]["eventId"] not in booked]
    print(f"\n{len(legs)} new legs pass")
    if a.book and legs:
        d = http("https://www.sportybet.com/api/ng/orders/share", data=json.dumps({"selections": [l["sel"] for l in legs]}).encode())
        code = (d.get("data") or {}).get("shareCode")
        tot = 1.0
        for l in legs:
            tot *= l["odds"]
        print(f"CODE {code} | {len(legs)} legs | total odds {tot:.2f}")
        (HERE / "reports" / f"booked_apif_{datetime.now():%Y-%m-%d_%H%M}.json").write_text(
            json.dumps([{"ticket": "API-Football favourites", "code": code, "odds": round(tot, 2), "legs": legs}], indent=2))


if __name__ == "__main__":
    main()
