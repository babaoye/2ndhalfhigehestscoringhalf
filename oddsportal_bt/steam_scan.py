"""Steam scan: upcoming OddsPortal games where the market consensus has moved since opening, vs SportyBet's current price.
Backtest (7 yrs football 1X2): teams whose consensus implied prob rose >=8 pts open->close returned +26%/bet at the
OPENING price, -0.3% at the closing average. So: if the market has moved and SportyBet still pays near the old price -> value.

  python steam_scan.py [days ahead, default 1]
"""
import datetime as dt, json, statistics as S, sys, time
from concurrent.futures import ThreadPoolExecutor
import op_client as op
from collect import fetch_match_odds
from book_favs import sporty_events, sim

days = int(sys.argv[1]) if len(sys.argv) > 1 else 1
rows = []
for k in range(days + 1):
    ds = (dt.date.today() + dt.timedelta(days=k)).strftime("%Y%m%d")
    d = op.fetch(f"/ajax-nextgames-popular-leagues/1/1/{ds}", cache=False).get("d", {})
    rows += [r for r in d.get("rows") or [] if r.get("event-stage-id") == 1 and r.get("date-start-timestamp", 0) > time.time() + 1800]
print(len(rows), "upcoming OddsPortal games", flush=True)

def odds(r):
    try:
        _, o, err = fetch_match_odds(r["encodeEventId"], "football", ["1X2_FT"], refresh=True)
    except Exception as e:
        return r, None
    v = next(iter(o.values()), None) or {}
    return r, v.get(0.0) or v.get(0) or None

with ThreadPoolExecutor(4) as ex:
    got = list(ex.map(odds, rows))
sp = sporty_events("1")
out = []
for r, v in got:
    if not v:
        continue
    books = [b for b in v["close"] if b in v["open"]]
    if len(books) < 4:
        continue
    cur = [S.mean(v["close"][b][i] for b in books) for i in range(3)]
    opn = [S.mean(v["open"][b][i] for b in books) for i in range(3)]
    fair = [(1 / x) / sum(1 / y for y in cur) for x in cur]
    e = max(sp, key=lambda e: sim(r["home-name"], e["homeTeamName"]) + sim(r["away-name"], e["awayTeamName"]), default=None)
    s = e and sim(r["home-name"], e["homeTeamName"]) + sim(r["away-name"], e["awayTeamName"])
    spo = None
    if e and s >= 1.3:
        m = next((m for m in e.get("markets") or [] if str(m.get("id")) == "1"), None)
        if m:
            spo = {o["desc"]: float(o["odds"]) for o in m.get("outcomes") or [] if o.get("odds")}
    for i, nm in enumerate(("Home", "Draw", "Away")):
        rise = 1 / cur[i] - 1 / opn[i]
        out.append({"ko": dt.datetime.fromtimestamp(r["date-start-timestamp"], dt.timezone(dt.timedelta(hours=1))).strftime("%m-%d %H:%M"),
                    "game": f"{r['home-name']} v {r['away-name']}", "lg": f"{r.get('country-name')}: {r.get('tournament-name')}", "side": nm,
                    "open": opn[i], "cur": cur[i], "rise": rise, "fair": fair[i], "nb": len(books),
                    "sporty": (spo or {}).get(nm), "sp_ev": e["eventId"] if spo else None})
out.sort(key=lambda x: -x["rise"])
print(f"{'kick-off':<12}{'game':<44}{'pick':<6}{'open':>6}{'now':>6}{'moved':>7}{'fair':>6}{'Sporty':>8}{'value':>7}")
for x in out[:40]:
    val = f"{x['sporty'] * x['fair'] - 1:+.0%}" if x["sporty"] else "  -"
    print(f"{x['ko']:<12}{x['game'][:43]:<44}{x['side']:<6}{x['open']:6.2f}{x['cur']:6.2f}{x['rise']:+7.1%}{x['fair']:6.0%}{(x['sporty'] or 0):8.2f}{val:>7}")
json.dump(out, open(f"reports/steam_{dt.date.today()}.json", "w"), indent=1)
