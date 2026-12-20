"""Basketball rule straight from API-Basketball: back the AWAY favourite when its chance is 80-90%
(Pinnacle de-vigged if offered, else the bookmaker average - both held over 4 seasons), only in the 14 pro
leagues the backtest covered, only if SportyBet's price >= the bookmaker average.

  python apib_picks.py 2026-11-13 2026-11-14          # dry run
  python apib_picks.py 2026-11-13 2026-11-14 --book   # also create a SportyBet code (no money placed)
"""
import argparse, json, time
from datetime import datetime
from pathlib import Path

from book_favs import http, apif_keys, sim, LAGOS
from bb_picks import sporty_bb

HERE = Path(__file__).parent
API = "https://v1.basketball.api-sports.io"
# (country, league name) as API-Basketball names them - the leagues in the OddsPortal backtest
TESTED = {("USA", "NBA"), ("Europe", "Euroleague"), ("Spain", "ACB"), ("Germany", "BBL"), ("France", "LNB"),
          ("Italy", "Lega A"), ("Turkey", "Basketbol Süper Ligi"), ("Turkey", "Super Lig"), ("Turkey", "Super Ligi"), ("Europe", "ABA League"),
          ("Europe", "Eurocup"), ("Israel", "Super League"), ("Israel", "Winner League"), ("Europe", "Champions League"),
          ("Lithuania", "LKL"), ("Greece", "A1"), ("Greece", "Basket League"), ("Australia", "NBL")}


def get(path, key):
    for _ in range(3):
        d = http(API + path, headers={"x-apisports-key": key, "Accept": "application/json"})
        if d.get("errors") and "rateLimit" in str(d["errors"]):
            time.sleep(20); continue
        if d.get("errors"):
            raise RuntimeError(f"{path}: {d['errors']}")
        return d
    raise RuntimeError(f"{path}: rate limited")


def home_away(bm):
    for b in bm.get("bets") or []:
        if b.get("name") == "Home/Away":  # winner incl. overtime
            v = {x["value"]: float(x["odd"]) for x in b.get("values") or []}
            if v.get("Home", 0) > 1 and v.get("Away", 0) > 1:
                return [v["Home"], v["Away"]]
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("days", nargs="+")
    ap.add_argument("--book", action="store_true")
    a = ap.parse_args()
    key, now, found = apif_keys()[0], time.time(), []
    for day in a.days:
        games = get(f"/games?date={day}&timezone=Africa/Lagos", key)["response"]
        tested = [g for g in games if (g["country"]["name"], g["league"]["name"]) in TESTED
                  and g["status"]["short"] == "NS" and g["timestamp"] >= now + 600]
        print(f"{day}: {len(games)} games, {len(tested)} upcoming in backtested leagues: "
              f"{sorted({g['league']['name'] for g in tested})}")
        for g in tested:
            r = get(f"/odds?game={g['id']}", key).get("response") or []
            books = {b["id"]: home_away(b) for b in (r[0]["bookmakers"] if r else [])}
            books = {k: v for k, v in books.items() if v}
            if len(books) < 3:
                continue
            names = {b["id"]: b["name"] for b in r[0]["bookmakers"]}
            pin = next((k for k, n in names.items() if n == "Pinnacle" and k in books), None)
            avg = [sum(v[i] for v in books.values()) / len(books) for i in (0, 1)]
            src = books[pin] if pin else avg
            p_away = (1 / src[1]) / (1 / src[0] + 1 / src[1])
            if 0.80 <= p_away <= 0.90:
                found.append({"g": g, "p": p_away, "avg": avg[1], "src": "Pinnacle" if pin else "avg", "n": len(books)})
            time.sleep(0.2)

    print(f"\n{len(found)} away favourites at 80-90%\n")
    evs, legs = (sporty_bb() if found else []), []
    for x in sorted(found, key=lambda x: x["g"]["timestamp"]):
        g = x["g"]; home, away = g["teams"]["home"]["name"], g["teams"]["away"]["name"]
        ko = datetime.fromtimestamp(g["timestamp"], LAGOS)
        tag = f"{ko:%a %d %H:%M} {g['league']['name']} | {home} v {away} -> {away} ({x['p']:.0%} {x['src']}, avg {x['avg']:.2f} over {x['n']} books)"
        near = [e for e in evs if abs(e.get("estimateStartTime", 0) / 1000 - g["timestamp"]) <= 3 * 3600]
        best = max(near, key=lambda e: sim(home, e.get("homeTeamName")) + sim(away, e.get("awayTeamName")), default=None)
        if not best or sim(home, best.get("homeTeamName")) + sim(away, best.get("awayTeamName")) < 1.4:
            print(f"  NOT ON SPORTYBET  {tag}"); continue
        m = next((m for m in best.get("markets") or [] if str(m.get("id")) == "219"), None)
        oc = m and next((o for o in m.get("outcomes") or [] if str(o.get("id")) == "5"), None)
        if not oc:
            print(f"  NO WINNER PRICE   {tag}"); continue
        odds = float(oc["odds"]); ok = odds >= x["avg"] - 0.005
        print(f"  {'OK  ' if ok else 'SKIP'} {tag} | SportyBet {best['homeTeamName']} v {best['awayTeamName']} @ {odds:.2f}"
              f"{'' if ok else ' (below average: no edge)'}")
        if ok:
            legs.append({"ko": f"{ko:%Y-%m-%d %H:%M}", "comp": g["league"]["name"], "game": f"{best['homeTeamName']} v {best['awayTeamName']}",
                         "pick": best["awayTeamName"], "odds": odds, "p": x["p"], "apib_game": g["id"],
                         "sel": {"eventId": best["eventId"], "marketId": "219", "specifier": "", "outcomeId": "5"}})
    print(f"\n{len(legs)} legs pass")
    if a.book and legs:
        d = http("https://www.sportybet.com/api/ng/orders/share", data=json.dumps({"selections": [l["sel"] for l in legs]}).encode())
        code = (d.get("data") or {}).get("shareCode")
        tot = 1.0
        for l in legs:
            tot *= l["odds"]
        print(f"CODE {code} | {len(legs)} legs | total odds {tot:.2f}")
        (HERE / "reports" / f"booked_bb_{datetime.now():%Y-%m-%d_%H%M}.json").write_text(
            json.dumps([{"ticket": "basketball away favs", "code": code, "odds": round(tot, 2), "legs": legs}], indent=2))


if __name__ == "__main__":
    main()
