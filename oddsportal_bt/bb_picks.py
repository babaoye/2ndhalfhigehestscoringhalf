"""Basketball rule that held up over 4 seasons: back the AWAY favourite when its sharp chance is 80-90%.
Finds upcoming games on OddsPortal, matches them on SportyBet (price must be >= OddsPortal average),
vets them with API-Basketball, and optionally books a SportyBet code (no money placed).

  python bb_picks.py --to 2026-11-15          # dry run
  python bb_picks.py --to 2026-11-15 --book   # also create the booking code
"""
import argparse, datetime as dt, json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import op_client as op
from collect import fetch_match_odds
from backtest import consensus, sharp_fair
import picks
from book_favs import sporty_all, http, sim, apif_keys, LAGOS

HERE = Path(__file__).parent


def popular(day):
    d = op.fetch(f"/ajax-nextgames-popular-leagues/3/1/{day:%Y%m%d}", cache=False).get("d", {})
    return [{"eid": r["encodeEventId"], "ts": r.get("date-start-timestamp"), "home": r.get("home-name"),
             "away": r.get("away-name"),
             "league": ((r.get("breadcrumbs") or {}).get("tournament") or {}).get("url", "").strip("/")}
            for r in d.get("rows") or [] if r.get("event-stage-id") == 1]


def sporty_bb():
    """every SportyBet basketball game (NBA also asked for by id)"""
    return sporty_all(2, "219", (132,))


def apib_games(day, keys):
    for k in keys:
        try:
            d = http(f"https://v1.basketball.api-sports.io/games?date={day}&timezone=Africa/Lagos",
                     headers={"x-apisports-key": k, "Accept": "application/json"})
        except Exception:
            continue
        if not d.get("errors"):
            return d.get("response") or []
    return None


def main():
    ap = argparse.ArgumentParser()
    today = dt.date.today()
    ap.add_argument("--to", default=str(today + dt.timedelta(days=(6 - today.weekday()) % 7)))
    ap.add_argument("--book", action="store_true")
    a = ap.parse_args()
    end = dt.date.fromisoformat(a.to)
    t0 = int(dt.datetime.now().timestamp()) + 600
    t1 = int(dt.datetime.combine(end, dt.time(23, 59)).timestamp())

    leagues = json.loads((HERE / "leagues.json").read_text())["basketball_top"]
    games = {}
    with ThreadPoolExecutor(4) as ex:
        for res in ex.map(lambda l: picks._safe(picks.upcoming, l, t0, t1), leagues):
            for g in res or []:
                games[g["eid"]] = g
        days = [today + dt.timedelta(days=i) for i in range((end - today).days + 1)]
        for res in ex.map(lambda d: picks._safe(popular, d), days):
            for g in res or []:
                if g["ts"] and t0 <= g["ts"] <= t1:
                    games.setdefault(g["eid"], g)
    tested = {l.strip("/") for l in leagues}
    games = {k: g for k, g in games.items() if (g.get("league") or "").strip("/") in tested}  # only the 14 backtested leagues
    print(f"{len(games)} upcoming basketball games on OddsPortal (pro leagues)")

    def one(g):
        try:
            _, mk, _ = fetch_match_odds(g["eid"], "basketball", ["ML_OT"], refresh=True)
        except Exception:
            return None
        books = ((mk.get((3, 1)) or {}).get(0.0) or {}).get("close") or {}
        s, c = sharp_fair(books, 2), consensus(books, 2)
        if not c or (not s and c[3] < 3):
            return None
        # sharp chance if OddsPortal serves the sharp books, else the bookie-average chance
        # (backtest with fair=avg: 604 bets, 90.9% vs 84.6%, +2.5%)
        p_away, src = (s[0][1], "sharp") if s else (c[2][1], "avg")
        return {**g, "p": p_away, "src": src, "avg": c[0][1]} if 0.80 <= p_away <= 0.90 else None

    with ThreadPoolExecutor(4) as ex:
        cands = sorted([r for r in ex.map(one, games.values()) if r], key=lambda r: r["ts"])
    print(f"{len(cands)} games where the AWAY team is an 80-90% sharp favourite\n")
    if not cands:
        return

    evs, keys, apib, legs = sporty_bb(), apif_keys(), {}, []
    for g in cands:
        ko = dt.datetime.fromtimestamp(g["ts"], LAGOS)
        tag = f"{ko:%a %d %H:%M} {g['league'].replace('basketball/', '')} | {g['home']} v {g['away']} -> {g['away']} ({g['p']:.0%} {g['src']}, OP avg {g['avg']:.2f})"
        near = [e for e in evs if abs(e.get("estimateStartTime", 0) / 1000 - g["ts"]) <= 3 * 3600]
        best = max(near, key=lambda e: sim(g["home"], e.get("homeTeamName")) + sim(g["away"], e.get("awayTeamName")), default=None)
        if not best or sim(g["home"], best.get("homeTeamName")) + sim(g["away"], best.get("awayTeamName")) < 1.4:
            print(f"  NOT ON SPORTYBET  {tag}"); continue
        m = next((m for m in best.get("markets") or [] if str(m.get("id")) == "219"), None)
        oc = m and next((o for o in m.get("outcomes") or [] if str(o.get("id")) == "5"), None)
        if not oc:
            print(f"  NO WINNER PRICE   {tag}"); continue
        odds = float(oc["odds"])
        day = f"{ko:%Y-%m-%d}"
        if day not in apib:
            apib[day] = apib_games(day, keys)
        vet = "API-Basketball unavailable (date outside free plan?)"
        if apib[day] is not None:
            f = max(apib[day], key=lambda f: sim(g["home"], f["teams"]["home"]["name"]) + sim(g["away"], f["teams"]["away"]["name"]), default=None)
            if f and sim(g["home"], f["teams"]["home"]["name"]) + sim(g["away"], f["teams"]["away"]["name"]) >= 1.4:
                st = f["status"]["short"]
                vet = (f"OK {f['league']['name']} | {f['teams']['home']['name']} v {f['teams']['away']['name']} | {f['date'][11:16]}"
                       if st == "NS" else f"FAIL status {st}")
            else:
                vet = "FAIL not found in API-Basketball"
        price_ok = odds >= g["avg"] - 0.005
        ok = price_ok and vet.startswith("OK")
        print(f"  {'OK  ' if ok else 'SKIP'} {tag} | SportyBet {best['homeTeamName']} v {best['awayTeamName']} @ {odds:.2f}"
              f" {'' if price_ok else '(below OP avg)'} | vet: {vet}")
        if ok:
            legs.append({"ko": f"{ko:%Y-%m-%d %H:%M}", "comp": g["league"], "game": f"{best['homeTeamName']} v {best['awayTeamName']}",
                         "pick": best["awayTeamName"], "odds": odds, "p": g["p"],
                         "sel": {"eventId": best["eventId"], "marketId": "219", "specifier": "", "outcomeId": "5"}})

    print(f"\n{len(legs)} legs pass price + vetting")
    if a.book and legs:
        d = http("https://www.sportybet.com/api/ng/orders/share", data=json.dumps({"selections": [l["sel"] for l in legs]}).encode())
        code = (d.get("data") or {}).get("shareCode")
        tot = 1.0
        for l in legs:
            tot *= l["odds"]
        print(f"CODE {code} | {len(legs)} legs | total odds {tot:.2f}")
        (HERE / "reports" / f"booked_bb_{dt.datetime.now():%Y-%m-%d_%H%M}.json").write_text(
            json.dumps([{"ticket": "basketball away favs", "code": code, "odds": round(tot, 2), "legs": legs}], indent=2))


if __name__ == "__main__":
    main()
