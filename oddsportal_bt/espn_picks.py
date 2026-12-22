"""Basketball Tier 1 favourites from ESPN BPI + bookmaker consensus (NBA, NCAA men).

Backtest (espn_bpi_bt.py, 22 Dec 2026; 13,339 ESPN games, 4,185 matched to OddsPortal closing moneylines):
ESPN favourite chance >= 0.90 AND ESPN >= the de-margined bookmaker consensus:
    ALL n=217 won 97.2% (market said 90.5%), return +1.9%;  TRAIN n=63 95.2%;  TEST n=154 98.1%.
est = 0.952 (the lower period). Leg kept if est x SportyBet "Winner (incl. OT)" price >= 1.02 (price >= 1.072).
ESPN 0.80-0.90 favourites win only at the market rate -> not used.
Live: ESPN site API summary predictor (free), The Odds API h2h (eu,uk,us), SportyBet market 219.

    python espn_picks.py [--to 2026-12-23] [--book]
"""
import argparse, datetime as dt, json, re, statistics
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from book_favs import sporty_all, sim, LAGOS
from book_batch import book, price_now
from tier2_favs import odds_api
from espn_bpi_collect import g

HERE = Path(__file__).parent
EST, MIN_ESPN = 0.952, 0.90
LG = {"nba": "basketball_nba", "mens-college-basketball": "basketball_ncaab"}


def espn_games(lg, days):
    out = []
    grp = "&groups=50" if "college" in lg else ""
    for d in days:
        s = g(f"https://site.api.espn.com/apis/site/v2/sports/basketball/{lg}/scoreboard?dates={d:%Y%m%d}&limit=400{grp}") or {}
        for e in s.get("events") or []:
            c = e["competitions"][0]
            if c["status"]["type"].get("state") != "pre":
                continue
            t = {x["homeAway"]: x["team"]["displayName"] for x in c["competitors"]}
            out.append({"id": e["id"], "ko": dt.datetime.fromisoformat(e["date"].replace("Z", "+00:00")).astimezone(LAGOS),
                        "home": t["home"], "away": t["away"], "lg": lg})

    def pred(x):
        p = (g(f"https://site.api.espn.com/apis/site/v2/sports/basketball/{lg}/summary?event={x['id']}") or {}).get("predictor") or {}
        try:
            x["pe"] = float(p["homeTeam"]["gameProjection"]) / 100
        except (KeyError, TypeError, ValueError):
            try:
                x["pe"] = 1 - float(p["awayTeam"]["gameProjection"]) / 100
            except (KeyError, TypeError, ValueError):
                x["pe"] = None
        return x

    with ThreadPoolExecutor(6) as ex:
        return [x for x in ex.map(pred, out) if x["pe"] is not None]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--to", default=str(dt.date.today() + dt.timedelta(days=1)))
    ap.add_argument("--book", action="store_true")
    a = ap.parse_args()
    key = re.search(r"ODDS_API_KEY\s*=\s*(\S+)", (HERE.parent / ".env").read_text()).group(1).strip("\"'")
    now = dt.datetime.now(LAGOS) + dt.timedelta(minutes=20)
    end = dt.datetime.combine(dt.date.fromisoformat(a.to), dt.time(23, 59), LAGOS)
    us_days = sorted({(now - dt.timedelta(hours=6)).date() + dt.timedelta(days=i) for i in range((end.date() - now.date()).days + 2)})
    sb = sporty_all(2, "219")
    legs, rem = [], None
    for lg, ok in LG.items():
        eg = [x for x in espn_games(lg, us_days) if now <= x["ko"] <= end]
        strong = [x for x in eg if max(x["pe"], 1 - x["pe"]) >= MIN_ESPN]
        print(f"{lg}: {len(eg)} ESPN games in window, {len(strong)} with an ESPN favourite >= 90%")
        if not strong:
            continue
        oa, rem = odds_api(f"/sports/{ok}/odds/?regions=eu,uk,us&markets=h2h&oddsFormat=decimal", key)
        for x in strong:
            o = max(oa, key=lambda y: sim(y["home_team"], x["home"]) + sim(y["away_team"], x["away"]), default=None)
            fh = []
            if o and sim(o["home_team"], x["home"]) + sim(o["away_team"], x["away"]) >= 1.6:
                for b in o.get("bookmakers") or []:
                    m = next((m for m in b["markets"] if m["key"] == "h2h"), None)
                    p = {y["name"]: y["price"] for y in (m or {}).get("outcomes", [])}
                    if o["home_team"] in p and o["away_team"] in p:
                        fh.append((1 / p[o["home_team"]]) / (1 / p[o["home_team"]] + 1 / p[o["away_team"]]))
            mk = statistics.mean(fh) if len(fh) >= 3 else None
            ts = x["ko"].timestamp()
            near = [e for e in sb if abs(e["estimateStartTime"] / 1000 - ts) <= 3 * 3600]
            e = max(near, key=lambda e: sim(x["home"], e["homeTeamName"]) + sim(x["away"], e["awayTeamName"]), default=None)
            if not e or sim(x["home"], e["homeTeamName"]) + sim(x["away"], e["awayTeamName"]) < 1.4:
                print(f"   not on SportyBet: {x['home']} v {x['away']}"); continue
            m = next((m for m in e.get("markets") or [] if str(m["id"]) == "219"), None)
            home = x["pe"] >= 0.5
            pe = x["pe"] if home else 1 - x["pe"]
            pm = None if mk is None else (mk if home else 1 - mk)
            oc = next((oo for oo in (m or {}).get("outcomes", []) if oo["id"] == ("4" if home else "5")), None)
            price = float(oc["odds"]) if oc and oc.get("odds") else 0
            team = e["homeTeamName"] if home else e["awayTeamName"]
            ok_ = pm is not None and pe >= pm and EST * price >= 1.02
            print(f"  {'PASS' if ok_ else 'no  '} {x['ko']:%a %H:%M} {team[:26]:26} ESPN {pe:.1%}  market {'-' if pm is None else f'{pm:.1%}'}"
                  f"  SportyBet {price:.2f}  value {EST * price:.3f}")
            if ok_:
                legs.append({"eventId": e["eventId"], "marketId": "219", "specifier": m.get("specifier") or "", "outcomeId": oc["id"],
                             "sport": "basketball", "type": "basketball ESPN fav", "game": f"{e['homeTeamName']} v {e['awayTeamName']}",
                             "pick": team, "tour": e["_tour"], "espn": round(pe, 3), "mkt": round(pm, 3), "est": EST, "price": price,
                             "ko": x["ko"].strftime("%a %H:%M")})
    print(f"\nOdds API credits left: {rem}")
    for r in legs:
        r["now"] = price_now(r) or 0
    legs = [r for r in legs if EST * r["now"] >= 1.02][:30]
    res = {"legs": legs}
    if legs:
        odds = 1.0
        for r in legs:
            odds *= r["now"]
        print(f"{len(legs)} legs, odds {odds:.2f}, all-win chance {EST ** len(legs):.1%}")
    if a.book and legs:
        code, odds, n = book(legs)
        res.update(code=code, odds=odds)
        print(f"BOOKED {code}: {n} legs, odds {odds}")
    out = HERE / "reports" / f"espn_picks_{dt.date.today()}.json"
    out.write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
    print("saved", out)


if __name__ == "__main__":
    main()
