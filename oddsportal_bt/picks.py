"""Upcoming-game picker for the one rule that held up over 4 seasons (stage 3 football):

    Back the match FAVOURITE when the SHARP price (BetInAsia / Betfair Exchange, de-vigged)
    gives it a 70-90% chance.  Backtest 2023-2026: 2,010 bets, 80.8% won vs 77.0% expected,
    ROI +1.6% at the average bookie price, +4.5% as 2-leg and +8.3% as 3-leg accas.

Usage:
  python picks.py                         # now .. coming Sunday, all tested leagues
  python picks.py --to 2026-11-15 --min-prob 0.70 --max-prob 0.90
Writes reports/picks_<date>.md.  Every pick must still be vetted (API-Football) and its
SportyBet price compared with the OddsPortal average before booking.
"""
import argparse, datetime as dt, json, re, sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import op_client as op
from collect import fetch_match_odds
from backtest import consensus, sharp_fair

HERE = Path(__file__).parent
FIELD = {k: re.compile(r'"%s":(?:"([^"]*)"|(-?\d+))' % re.escape(k)) for k in
         ["home-name", "away-name", "encodeEventId", "date-start-timestamp", "event-stage-id"]}
# league quality from the 4-season backtest (avg-price ROI of the favourite rule)
LEAGUE_NOTE = {"spain/laliga": "best (+9.6%)", "europe/champions-league": "strong (+5.0%)",
               "turkey/super-lig": "good (+3.9%)", "portugal/liga-portugal": "good (+3.3%)",
               "europe/europa-league": "good (+2.8%)", "england/premier-league": "ok (+2.6%)",
               "netherlands/eredivisie": "WEAK (-4.2%)", "germany/bundesliga": "weak (-1.4%)",
               "france/ligue-1": "weak (-1.5%)", "belgium/jupiler-pro-league": "weak (-1.8%)"}


def _get(chunk, k):
    m = FIELD[k].search(chunk)
    return None if not m else (m.group(1) if m.group(1) is not None else int(m.group(2)))


def upcoming(league, t0, t1):
    html = op.get_html(f"/{league}/").replace('\\"', '"')
    out = {}
    for chunk in html.split('{"id":')[1:]:
        chunk = chunk[:4000]
        eid, ts = _get(chunk, "encodeEventId"), _get(chunk, "date-start-timestamp")
        if not eid or not ts or _get(chunk, "event-stage-id") not in (1, None):
            continue
        if t0 <= int(ts) <= t1:
            out[eid] = {"eid": eid, "league": league, "ts": int(ts),
                        "home": _get(chunk, "home-name"), "away": _get(chunk, "away-name")}
    return list(out.values())


def bookie_names():
    try:
        con = sqlite3.connect(HERE / "op_backtest.db")
        return {str(r[0]): r[1] for r in con.execute("SELECT id, name FROM bookies")}
    except Exception:
        return {}


def main():
    ap = argparse.ArgumentParser()
    today = dt.date.today()
    sunday = today + dt.timedelta(days=(6 - today.weekday()) % 7)
    ap.add_argument("--to", default=str(sunday))
    ap.add_argument("--min-prob", type=float, default=0.70)
    ap.add_argument("--max-prob", type=float, default=0.90)
    ap.add_argument("--presets", default="football_top,football_second")
    a = ap.parse_args()
    t0 = int(dt.datetime.now().timestamp())
    t1 = int(dt.datetime.combine(dt.date.fromisoformat(a.to), dt.time(23, 59)).timestamp())
    presets = json.loads((HERE / "leagues.json").read_text())
    leagues = [l for p in a.presets.split(",") for l in presets[p]]

    games = []
    with ThreadPoolExecutor(6) as ex:
        for res in ex.map(lambda l: (l, _safe(upcoming, l, t0, t1)), leagues):
            games += res[1] or []
    print(f"{len(games)} upcoming games in {len(leagues)} tested leagues, now .. {a.to}")

    def odds(g):
        try:
            _, mk, err = fetch_match_odds(g["eid"], "football", ["1X2_FT"], refresh=True)
            lines = (mk or {}).get((1, 2)) or {}
            return g, (lines.get(0.0) or {}).get("close") or {}
        except Exception:
            return g, {}

    names = bookie_names()
    picks, no_sharp = [], 0
    with ThreadPoolExecutor(6) as ex:
        for g, books in ex.map(odds, games):
            c = consensus(books, 3)
            sf = sharp_fair(books, 3)
            if not c or c[3] < 3:
                continue
            if not sf:
                no_sharp += 1
                continue
            avg, mx, _, nb = c
            probs, sbk = sf
            i = 0 if probs[0] >= probs[2] else 2
            p = probs[i]
            if not (a.min_prob <= p <= a.max_prob):
                continue
            best_bk = max((bk for bk, v in books.items() if len(v) == 3), key=lambda bk: books[bk][i])
            picks.append({**g, "side": "home" if i == 0 else "away",
                          "team": g["home"] if i == 0 else g["away"], "prob": p,
                          "fair_odds": 1 / p, "avg": avg[i], "best": mx[i],
                          "best_bk": names.get(best_bk, best_bk), "nbooks": nb,
                          "sharp": names.get(sbk, sbk)})
    picks.sort(key=lambda x: x["ts"])

    lines = [f"# Picks: favourite at 70-90% (sharp price), {dt.date.today()} .. {a.to}", "",
             f"Rule: back the favourite when the de-vigged sharp price is {a.min_prob:.0%}-{a.max_prob:.0%}. "
             "Backtest 2023-2026: 2,010 bets, won 80.8% vs 77.0% expected, +1.6% ROI at the average price.", "",
             "**Only bet a pick if your bookie's odds >= the 'Avg' column** (ideally near 'Best'). "
             "Vet every leg with API-Football before booking.", "",
             "| Kick-off | League | Match | Back | Chance | Fair odds | Avg odds | Best odds (book) | League record |",
             "|---|---|---|---|---|---|---|---|---|"]
    for p in picks:
        ko = dt.datetime.fromtimestamp(p["ts"]).strftime("%a %d %b %H:%M")
        lg = p["league"].replace("football/", "")
        lines.append(f"| {ko} | {lg} | {p['home']} vs {p['away']} | **{p['team']}** ({p['side']}) | "
                     f"{p['prob']:.0%} | {p['fair_odds']:.2f} | {p['avg']:.2f} | {p['best']:.2f} ({p['best_bk']}) | "
                     f"{LEAGUE_NOTE.get(lg, '-')} |")
    if not picks:
        lines.append("| - | - | no game fits the rule in this window | | | | | | |")
    lines += ["", f"Games checked: {len(games)}; skipped for no sharp price yet: {no_sharp} "
              "(sharp books often post closer to kick-off - re-run nearer the day)."]
    out = HERE / "reports" / f"picks_{dt.date.today()}.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    print(f"\nwritten: {out}")


def _safe(fn, *args):
    try:
        return fn(*args)
    except Exception as e:
        print(f"  skip {args[0]}: {str(e)[:100]}")
        return []


if __name__ == "__main__":
    main()
