"""Match predictions for upcoming football games (now .. --to): win/draw/win %, best double chance,
Over/Under 2.5 % — from the de-vigged SHARP price (BetInAsia / Betfair Exchange), else the
bookie average. These are probability forecasts, not value bets: only the 'BET' flag (favourite
70-90% sharp, the rule that held up over 4 seasons) has a proven edge.

  python predict.py --to 2026-11-15
Writes reports/predictions_<date>.md
"""
import argparse, datetime as dt, json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import op_client as op
from collect import fetch_match_odds
from backtest import consensus, sharp_fair
from markets import fair_probs
import picks

HERE = Path(__file__).parent


def popular(day):
    d = op.fetch(f"/ajax-nextgames-popular-leagues/1/1/{day:%Y%m%d}", cache=False).get("d", {})
    out = []
    for r in d.get("rows") or []:
        if r.get("event-stage-id") != 1:
            continue
        out.append({"eid": r["encodeEventId"], "ts": r.get("date-start-timestamp"),
                    "home": r.get("home-name"), "away": r.get("away-name"),
                    "league": ((r.get("breadcrumbs") or {}).get("tournament") or {}).get("url", "").strip("/")})
    return out


def probs(books, n, total=1.0):
    s = sharp_fair(books, n, total)
    if s:
        return s[0], "sharp"
    c = consensus(books, n, total)
    return (c[2], "avg") if c and c[3] >= 3 else (None, None)


def main():
    ap = argparse.ArgumentParser()
    today = dt.date.today()
    ap.add_argument("--to", default=str(today + dt.timedelta(days=(6 - today.weekday()) % 7)))
    a = ap.parse_args()
    end = dt.date.fromisoformat(a.to)
    t0 = int(dt.datetime.now().timestamp())
    t1 = int(dt.datetime.combine(end, dt.time(23, 59)).timestamp())

    presets = json.loads((HERE / "leagues.json").read_text())
    leagues = presets["football_top"] + presets["football_second"]
    games = {}
    with ThreadPoolExecutor(6) as ex:
        for res in ex.map(lambda l: picks._safe(picks.upcoming, l, t0, t1), leagues):
            for g in res or []:
                games[g["eid"]] = g
        days = [today + dt.timedelta(days=i) for i in range((end - today).days + 1)]
        for res in ex.map(lambda d: picks._safe(popular, d), days):
            for g in res or []:
                if g["ts"] and t0 <= g["ts"] <= t1:
                    games.setdefault(g["eid"], g)
    games = list(games.values())
    print(f"{len(games)} upcoming games")

    def one(g):
        try:
            _, mk, _ = fetch_match_odds(g["eid"], "football", ["1X2_FT", "OU_FT"], refresh=True)
        except Exception:
            return g, None, None, None
        x12 = ((mk.get((1, 2)) or {}).get(0.0) or {}).get("close") or {}
        ou = ((mk.get((2, 2)) or {}).get(2.5) or {}).get("close") or {}
        p, src = probs(x12, 3)
        po, _ = probs(ou, 2)
        return g, p, src, po

    rows = []
    with ThreadPoolExecutor(6) as ex:
        for g, p, src, po in ex.map(one, games):
            if p:
                rows.append((g, p, src, po))
    rows.sort(key=lambda r: r[0]["ts"])

    L = [f"# Football predictions {today} .. {end}", "",
         "Chances come from the sharpest bookmaker prices with the margin removed (the most accurate public forecast). "
         "They tell you what is LIKELY, not what is good value: over 4 seasons, betting blindly on likely outcomes lost money. "
         "Only rows marked **BET** match the rule that made a profit (favourite 70-90% on the sharp price).", "",
         "| Kick-off | League | Match | Home % | Draw % | Away % | Most likely | Double chance | O2.5 % | Source | |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for g, p, src, po in rows:
        h, d, aw = p
        best = max(range(3), key=lambda i: p[i])
        likely = [g["home"], "Draw", g["away"]][best]
        dc = max([("1X", h + d), ("12", h + aw), ("X2", d + aw)], key=lambda x: x[1])
        fav = max(h, aw)
        bet = "**BET**" if src == "sharp" and 0.70 <= fav <= 0.90 else ""
        ko = dt.datetime.fromtimestamp(g["ts"]).strftime("%a %d %H:%M")
        lg = g["league"].replace("football/", "")
        L.append(f"| {ko} | {lg} | {g['home']} vs {g['away']} | {h:.0%} | {d:.0%} | {aw:.0%} | {likely} | "
                 f"{dc[0]} {dc[1]:.0%} | {'-' if not po else f'{po[0]:.0%}'} | {src} | {bet} |")
    out = HERE / "reports" / f"predictions_{today}.md"
    out.write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L))
    print(f"\nwritten: {out}")


if __name__ == "__main__":
    main()
