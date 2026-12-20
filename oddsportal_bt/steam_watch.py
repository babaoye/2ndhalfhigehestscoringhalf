"""Match-day watcher (one-off, run by hand): Pinnacle vs SportyBet 1X2 in the last ~90 min before kick-off.

Every CYCLE minutes, for leagues with a game kicking off in 10-90 min, pull odds (Odds API, 1 credit per league,
regions=eu), remember Pinnacle's first price we saw, and fetch that game's SportyBet price.
FLAG when SportyBet pays more than Pinnacle's fair (de-vigged) chance by >= MIN_VALUE, for sides with fair >= 35%.
STEAM tag when Pinnacle's implied chance rose >= 2 pts since we first saw it (sharp money arriving).
Nothing is booked here. Prints one line per flag (for a monitor) and logs every snapshot to reports/steam_watch_DATE.log.

  python steam_watch.py [--until 21:30] [--cycle 10] [--floor 280]
"""
import argparse, datetime as dt, json, re, time
from pathlib import Path

from book_favs import http, sim, sporty_events, LAGOS
from tier2_favs import odds_api, devig

HERE = Path(__file__).parent
MIN_VALUE = 0.03
ap = argparse.ArgumentParser()
ap.add_argument("--until", default="21:30"); ap.add_argument("--cycle", type=int, default=10); ap.add_argument("--floor", type=int, default=280)
a = ap.parse_args()
key = re.search(r"ODDS_API_KEY\s*=\s*(\S+)", (HERE.parent / ".env").read_text()).group(1).strip("\"'")
end = dt.datetime.combine(dt.date.today(), dt.time.fromisoformat(a.until), LAGOS)
LOG = open(HERE / "reports" / f"steam_watch_{dt.date.today()}.log", "a", encoding="utf-8")


def log(s, flag=False):
    LOG.write(f"{dt.datetime.now(LAGOS):%H:%M} {s}\n"); LOG.flush()
    if flag:
        print(s, flush=True)


sports, rem = odds_api("/sports/", key)
leagues = [s["key"] for s in sports if s["group"] == "Soccer" and s["active"] and "winner" not in s["key"]]
sched = {}  # league -> [(ko, home, away, id)]
for lk in leagues:  # events endpoint costs 0 credits
    try:
        ev, _ = odds_api(f"/sports/{lk}/events/?", key)
    except Exception:
        continue
    for g in ev:
        ko = dt.datetime.fromisoformat(g["commence_time"].replace("Z", "+00:00")).astimezone(LAGOS)
        if ko.date() == dt.date.today() and ko > dt.datetime.now(LAGOS):
            sched.setdefault(lk, []).append((ko, g["home_team"], g["away_team"], g["id"]))
n_games = sum(len(v) for v in sched.values())
log(f"START {n_games} games today in {len(sched)} Odds API leagues; credits left {rem}", True)

sp = [e for e in sporty_events("1") if dt.datetime.fromtimestamp(e["estimateStartTime"] / 1000, LAGOS).date() == dt.date.today()]
log(f"{len(sp)} SportyBet football games today", True)
spmap, first, flagged, last_pull = {}, {}, set(), {}


def sporty_for(g):
    if g[3] in spmap:
        return spmap[g[3]]
    ts = g[0].timestamp()
    near = [e for e in sp if abs(e["estimateStartTime"] / 1000 - ts) <= 3 * 3600]
    e = max(near, key=lambda e: sim(g[1], e["homeTeamName"]) + sim(g[2], e["awayTeamName"]), default=None)
    ok = e and sim(g[1], e["homeTeamName"]) + sim(g[2], e["awayTeamName"]) >= 1.3
    spmap[g[3]] = e if ok else None
    return spmap[g[3]]


def sporty_price(eid):
    for i in range(4):
        try:
            d = http(f"https://www.sportybet.com/api/ng/factsCenter/event?eventId={eid}&productId=3").get("data") or {}
        except Exception:
            d = {}
        m = next((m for m in d.get("markets") or [] if str(m.get("id")) == "1"), None)
        if m:
            o = {x["desc"]: float(x["odds"]) for x in m.get("outcomes") or [] if x.get("odds") and x.get("isActive", 1)}
            return [o.get("Home"), o.get("Draw"), o.get("Away")], m.get("outcomes")
        time.sleep(3 + 2 * i)
    return None, None


while dt.datetime.now(LAGOS) < end:
    now = dt.datetime.now(LAGOS)
    due = [lk for lk, gs in sched.items() if any(10 <= (g[0] - now).total_seconds() / 60 <= 90 for g in gs)
           and (now - last_pull.get(lk, now - dt.timedelta(hours=1))).total_seconds() >= a.cycle * 60 - 30]
    for lk in due:
        if rem is not None and int(rem) <= a.floor:
            log(f"credit floor reached ({rem}) - stopping", True); raise SystemExit
        try:
            games, rem = odds_api(f"/sports/{lk}/odds/?regions=eu&markets=h2h&oddsFormat=decimal", key)
        except Exception as e:
            log(f"odds error {lk}: {e}"); continue
        last_pull[lk] = now
        for g in games:
            ko = dt.datetime.fromisoformat(g["commence_time"].replace("Z", "+00:00")).astimezone(LAGOS)
            mins = (ko - now).total_seconds() / 60
            if not 10 <= mins <= 90:
                continue
            pin = None
            for b in g.get("bookmakers") or []:
                if b["key"] == "pinnacle":
                    o = {x["name"]: x["price"] for x in b["markets"][0]["outcomes"]}
                    if g["home_team"] in o and "Draw" in o:
                        pin = [o[g["home_team"]], o["Draw"], o[g["away_team"]]]
            if not pin:
                continue
            fair = devig(pin)
            first.setdefault(g["id"], fair)
            e = sporty_for((ko, g["home_team"], g["away_team"], g["id"]))
            if not e:
                log(f"no SportyBet match: {g['home_team']} v {g['away_team']}"); continue
            spo, outs = sporty_price(e["eventId"])
            if not spo:
                continue
            for i, nm in enumerate(("Home", "Draw", "Away")):
                if not spo[i]:
                    continue
                val = spo[i] * fair[i] - 1
                move = fair[i] - first[g["id"]][i]
                line = (f"{ko:%H:%M} {g['home_team']} v {g['away_team']} [{lk}] {nm}: SportyBet {spo[i]:.2f} | Pinnacle {pin[i]:.2f} "
                        f"fair {fair[i]:.0%} | value {val:+.1%} | Pinnacle move since first seen {move:+.1%}")
                log(line)
                if fair[i] >= 0.35 and val >= MIN_VALUE and (e["eventId"], nm) not in flagged:
                    flagged.add((e["eventId"], nm))
                    oid = next((x["id"] for x in outs or [] if x["desc"] == nm), None)
                    log(("STEAM+VALUE " if move >= 0.02 else "VALUE ") + line + f" | {e['eventId']} outcome {oid}", True)
                    with open(HERE / "reports" / f"steam_flags_{dt.date.today()}.jsonl", "a") as f:
                        f.write(json.dumps({"ko": f"{ko:%Y-%m-%d %H:%M}", "game": f"{e['homeTeamName']} v {e['awayTeamName']}", "lg": lk,
                                            "side": nm, "sporty": spo[i], "pin": pin[i], "fair": fair[i], "value": val, "move": move,
                                            "eventId": e["eventId"], "marketId": "1", "specifier": "", "outcomeId": oid}) + "\n")
            time.sleep(1)
    left = [g for gs in sched.values() for g in gs if g[0] > now]
    if not left:
        break
    time.sleep(60)
log(f"END credits left {rem}", True)
