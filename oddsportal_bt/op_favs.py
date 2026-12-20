"""Football favourite legs from OddsPortal consensus (~10 books, de-vigged) for today..tomorrow, priced on SportyBet.
Legs: 1X2 favourite with fair >= 72%, or Double Chance (fav or draw) when fav 55-72%. SportyBet price >= 1.20.
Writes reports/op_favs_DATE.json  (p = consensus fair chance)."""
import datetime as dt, json, re, statistics as S, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import op_client as op
from collect import fetch_match_odds
from book_favs import sim, sporty_events, LAGOS

HERE = Path(__file__).parent
last_day = dt.date.today() + dt.timedelta(days=1)
ROW = re.compile(r'"home-name":"([^"]+)","away-name":"([^"]+)".{0,1500}?"event-stage-id":(\d+).{0,2500}?"encodeEventId":"(\w+)","colClassName":"datet t(\d+)', re.S)


def league_games(path):
    try:
        h = op.get_html(path).replace('\\"', '"')
    except Exception:
        return []
    return [{"eid": eid, "home": hm, "away": aw, "ko": dt.datetime.fromtimestamp(int(ts), LAGOS)} for hm, aw, st, eid, ts in ROW.findall(h)
            if st == "1" and dt.datetime.now(LAGOS) + dt.timedelta(minutes=40) <= dt.datetime.fromtimestamp(int(ts), LAGOS)
            and dt.datetime.fromtimestamp(int(ts), LAGOS).date() <= last_day]


with ThreadPoolExecutor(4) as ex:
    games = {g["eid"]: g for L in ex.map(league_games, json.load(open(HERE / "all_leagues_football.json"))) for g in L}
sp = sporty_events("1,10")
for g in games.values():
    near = [e for e in sp if abs(e["estimateStartTime"] / 1000 - g["ko"].timestamp()) <= 3 * 3600]
    e = max(near, key=lambda e: sim(g["home"], e["homeTeamName"]) + sim(g["away"], e["awayTeamName"]), default=None)
    g["sp"] = e if e and sim(g["home"], e["homeTeamName"]) + sim(g["away"], e["awayTeamName"]) >= 1.3 else None
G = [g for g in games.values() if g["sp"]]
print(len(games), "OddsPortal games,", len(G), "on SportyBet", flush=True)


def get(g):
    try:
        _, o, _ = fetch_match_odds(g["eid"], "football", ["1X2_FT"], refresh=True)
        v = next(iter(o.values()), None) or {}
        return g, v.get(0.0) or v.get(0)
    except Exception:
        return g, None


with ThreadPoolExecutor(4) as ex:
    got = list(ex.map(get, G))
legs = []
for g, v in got:
    if not v or len(v["close"]) < 5:
        continue
    cur = [S.mean(x[i] for x in v["close"].values()) for i in range(3)]
    fair = [(1 / x) / sum(1 / y for y in cur) for x in cur]
    e = g["sp"]
    mk = {str(m["id"]): {o["desc"]: (float(o["odds"]), o["id"]) for o in m.get("outcomes") or [] if o.get("odds")} for m in e.get("markets") or []}
    fav = 0 if fair[0] >= fair[2] else 2
    nm = "Home" if fav == 0 else "Away"
    base = {"ko": f"{g['ko']:%Y-%m-%d %H:%M}", "game": f"{e['homeTeamName']} v {e['awayTeamName']}", "lg": e["_tour"], "eventId": e["eventId"], "specifier": "", "nb": len(v["close"])}
    if fair[fav] >= 0.72 and nm in mk.get("1", {}) and mk["1"][nm][0] >= 1.20:
        legs.append({**base, "pick": f"{nm} win", "marketId": "1", "outcomeId": mk["1"][nm][1], "price": mk["1"][nm][0], "p": fair[fav]})
    elif 0.55 <= fair[fav] < 0.72 and mk.get("10"):
        dc = "Home or Draw" if fav == 0 else "Draw or Away"
        o = next((v for k, v in mk["10"].items() if k.replace(" ", "").lower() == dc.replace(" ", "").lower()), None) or \
            next((v for k, v in mk["10"].items() if k in ("1X", "X2") and k == ("1X" if fav == 0 else "X2")), None)
        if o and o[0] >= 1.20:
            legs.append({**base, "pick": dc, "marketId": "10", "outcomeId": o[1], "price": o[0], "p": fair[fav] + fair[1]})
for l in legs:
    l["edge"] = l["price"] * l["p"] - 1
legs.sort(key=lambda l: -l["edge"])
print(len(legs), "favourite / double-chance legs")
for l in legs[:40]:
    print(f"{l['ko'][5:]} {l['game'][:40]:<40} {l['lg'][:30]:<30} {l['pick']:<13} @{l['price']:.2f} fair {l['p']:.0%} value {l['edge']:+.1%}")
(HERE / "reports" / f"op_favs_{dt.date.today()}.json").write_text(json.dumps(legs, indent=1))
