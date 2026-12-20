"""OddsPortal watcher (one-off, run by hand) for lower leagues the Odds API/Pinnacle doesn't cover. No credits used.

1. Read every OddsPortal football league page (all_leagues_football.json) -> upcoming games today..--days ahead.
2. Keep games that are also on SportyBet (team names + kick-off).
3. Pull 1X2 opening + current prices from every bookie OddsPortal lists (~10). Consensus = average; fair = de-vigged.
   Refresh each game every --cycle min once it is within 2 h of kick-off.
4. FLAG when SportyBet pays >= 3% above the consensus fair chance (fair >= 35%, >= 5 books).
   STEAM tag when the consensus chance has risen >= 4 pts since opening (the +16-26% backtest signal).
Writes flags to reports/steam_flags_DATE.jsonl (same format as steam_watch.py). Nothing is booked here.

  python op_watch.py [--days 1] [--until "2026-12-07 21:30"] [--cycle 15]
"""
import argparse, datetime as dt, json, re, statistics as S, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import op_client as op
from collect import fetch_match_odds
from book_favs import http, sim, sporty_events, LAGOS

HERE = Path(__file__).parent
ap = argparse.ArgumentParser()
ap.add_argument("--days", type=int, default=1); ap.add_argument("--until", default=None); ap.add_argument("--cycle", type=int, default=15)
a = ap.parse_args()
last_day = dt.date.today() + dt.timedelta(days=a.days)
end = dt.datetime.fromisoformat(a.until).replace(tzinfo=LAGOS) if a.until else dt.datetime.combine(last_day, dt.time(21, 30), LAGOS)
LOG = open(HERE / "reports" / f"op_watch_{dt.date.today()}.log", "a", encoding="utf-8")
ROW = re.compile(r'"home-name":"([^"]+)","away-name":"([^"]+)".{0,1500}?"event-stage-id":(\d+).{0,2500}?"encodeEventId":"(\w+)","colClassName":"datet t(\d+)', re.S)


def log(s, flag=False):
    LOG.write(f"{dt.datetime.now(LAGOS):%m-%d %H:%M} {s}\n"); LOG.flush()
    if flag:
        print(s, flush=True)


def league_games(path):
    try:
        h = op.get_html(path).replace('\\"', '"')
    except Exception:
        return []
    out = []
    for hm, aw, stage, eid, ts in ROW.findall(h):
        ko = dt.datetime.fromtimestamp(int(ts), LAGOS)
        if stage == "1" and dt.datetime.now(LAGOS) + dt.timedelta(minutes=10) <= ko and ko.date() <= last_day:
            out.append({"eid": eid, "home": hm, "away": aw, "ko": ko, "lg": path})
    return out


paths = json.load(open(HERE / "all_leagues_football.json"))
with ThreadPoolExecutor(4) as ex:
    games = {g["eid"]: g for L in ex.map(league_games, paths) for g in L}
log(f"START OddsPortal: {len(games)} upcoming games today..{last_day} in {len(paths)} leagues", True)
sp = [e for e in sporty_events("1") if dt.datetime.fromtimestamp(e["estimateStartTime"] / 1000, LAGOS).date() <= last_day]
matched = {}
for g in games.values():
    ts = g["ko"].timestamp()
    near = [e for e in sp if abs(e["estimateStartTime"] / 1000 - ts) <= 3 * 3600]
    e = max(near, key=lambda e: sim(g["home"], e["homeTeamName"]) + sim(g["away"], e["awayTeamName"]), default=None)
    if e and sim(g["home"], e["homeTeamName"]) + sim(g["away"], e["awayTeamName"]) >= 1.3:
        g["sp"] = e; matched[g["eid"]] = g
log(f"{len(sp)} SportyBet games; {len(matched)} matched to OddsPortal", True)


def sporty_price(eid):
    for i in range(4):
        try:
            d = http(f"https://www.sportybet.com/api/ng/factsCenter/event?eventId={eid}&productId=3").get("data") or {}
        except Exception:
            d = {}
        m = next((m for m in d.get("markets") or [] if str(m.get("id")) == "1"), None)
        if m:
            return {x["desc"]: (float(x["odds"]), x["id"]) for x in m.get("outcomes") or [] if x.get("odds") and x.get("isActive", 1)}
        time.sleep(3 + 2 * i)
    return None


def check(g):
    try:
        _, o, _ = fetch_match_odds(g["eid"], "football", ["1X2_FT"], refresh=True)
    except Exception:
        return
    v = next(iter(o.values()), None) or {}
    v = v.get(0.0) or v.get(0)
    if not v:
        return
    books = [b for b in v["close"] if b in v["open"]]
    if len(books) < 5:
        return
    cur = [S.mean(v["close"][b][i] for b in books) for i in range(3)]
    opn = [S.mean(v["open"][b][i] for b in books) for i in range(3)]
    fair = [(1 / x) / sum(1 / y for y in cur) for x in cur]
    e = g["sp"]
    lst = {o["desc"]: float(o["odds"]) for m in e.get("markets") or [] if str(m.get("id")) == "1" for o in m.get("outcomes") or [] if o.get("odds")}
    if not any(lst.get(nm, 0) * fair[i] >= 1.0 for i, nm in enumerate(("Home", "Draw", "Away"))):
        return  # SportyBet listing nowhere near value - skip the detail call
    spo = sporty_price(e["eventId"])
    if not spo:
        return
    for i, nm in enumerate(("Home", "Draw", "Away")):
        if nm not in spo:
            continue
        price, oid = spo[nm]
        val, move = price * fair[i] - 1, 1 / cur[i] - 1 / opn[i]
        line = (f"{g['ko']:%m-%d %H:%M} {e['homeTeamName']} v {e['awayTeamName']} [{e['_tour']}] {nm}: SportyBet {price:.2f} | "
                f"{len(books)} books open {opn[i]:.2f} now {cur[i]:.2f} fair {fair[i]:.0%} | value {val:+.1%} | moved {move:+.1%}")
        log(line)
        key = (e["eventId"], nm)
        if fair[i] >= 0.35 and val >= 0.03 and key not in flagged:
            flagged.add(key)
            log(("STEAM+VALUE " if move >= 0.04 else "VALUE ") + "[OP] " + line, True)
            with open(HERE / "reports" / f"steam_flags_{dt.date.today()}.jsonl", "a") as f:
                f.write(json.dumps({"src": "oddsportal", "ko": f"{g['ko']:%Y-%m-%d %H:%M}", "game": f"{e['homeTeamName']} v {e['awayTeamName']}",
                                    "lg": e["_tour"], "side": nm, "sporty": price, "fair": fair[i], "value": val, "move": move, "nb": len(books),
                                    "eventId": e["eventId"], "marketId": "1", "specifier": "", "outcomeId": oid}) + "\n")


flagged, last = set(), {}
while dt.datetime.now(LAGOS) < end:
    now = dt.datetime.now(LAGOS)
    due = [g for g in matched.values() if g["ko"] > now + dt.timedelta(minutes=10)
           and (g["eid"] not in last or (g["ko"] - now <= dt.timedelta(hours=2) and now - last[g["eid"]] >= dt.timedelta(minutes=a.cycle)))]
    if due:
        with ThreadPoolExecutor(4) as ex:
            list(ex.map(check, due))
        for g in due:
            last[g["eid"]] = now
        log(f"cycle: checked {len(due)} games, {len(flagged)} flags so far", True)
    if not any(g["ko"] > now for g in matched.values()):
        break
    time.sleep(120)
log("END", True)
