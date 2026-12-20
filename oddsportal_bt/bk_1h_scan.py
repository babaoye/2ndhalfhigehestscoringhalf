"""Upcoming basketball 1st-half (and full-game) totals: opening vs current OddsPortal line, flagged by the
4-season backtest (bk_totals_bt.py / reports/bk_under_drop.txt):

  1st half UNDER when the consensus moved >= 5 prob pts toward Under (332 bets, 58% won, +8.5% avg price;
           but -6% in 2025/26 -> PAPER TEST)
  full game UNDER when moved >= 10 pts (123 bets, 62% won, +17.7%, positive every season)
  never back the OVER on a line that dropped (-10 to -22%)

Movement mostly happens in the last hours, so rescan on the day. Shows SportyBet's price for the same line
(1st half = market 68) when SportyBet has the game listed (~2 days ahead).

  python bk_1h_scan.py --to 2026-12-06
"""
import argparse, datetime as dt, json, statistics
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import picks
from collect import fetch_match_odds
from bb_picks import popular, sporty_bb
from book_favs import http, sim, LAGOS

HERE = Path(__file__).parent


def fair2(o, u):
    return (1 / o) / (1 / o + 1 / u)


def main_line(lines):
    """line nearest 50/50 on the current consensus, with open and current consensus P(over)."""
    best = None
    for line, d in (lines or {}).items():
        cl = [v for v in (d.get("close") or {}).values() if v and len(v) == 2]
        op = [v for v in (d.get("open") or {}).values() if v and len(v) == 2]
        if len(cl) < 4 or len(op) < 3:
            continue
        f = statistics.median(fair2(*v) for v in cl)
        if best is None or abs(f - 0.5) < abs(best[1] - 0.5):
            best = (line, f, statistics.median(fair2(*v) for v in op), statistics.mean(v[1] for v in cl), len(cl))
    return best


def sporty_lines(eid):
    d = http(f"https://www.sportybet.com/api/ng/factsCenter/event?eventId={eid}&productId=3").get("data") or {}
    out = {}
    for m in d.get("markets") or []:
        if str(m.get("id")) in ("68", "18") and (m.get("specifier") or "").startswith("total="):
            for o in m.get("outcomes") or []:
                if o.get("odds") and o.get("isActive", 1):
                    out[(str(m["id"]), m["specifier"][6:], o.get("desc", "").split()[0])] = float(o["odds"])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--to", default=str(dt.date.today() + dt.timedelta(days=9)))
    a = ap.parse_args()
    today = dt.date.today()
    end = dt.date.fromisoformat(a.to)
    t0 = int(dt.datetime.now().timestamp()) + 600
    t1 = int(dt.datetime.combine(end, dt.time(23, 59)).timestamp())
    leagues = json.loads((HERE / "leagues.json").read_text())["basketball_top"]
    games = {}
    with ThreadPoolExecutor(4) as ex:
        for res in ex.map(lambda l: picks._safe(picks.upcoming, l, t0, t1), leagues):
            for g in res or []:
                games[g["eid"]] = g
        for res in ex.map(lambda d: picks._safe(popular, d), [today + dt.timedelta(days=i) for i in range((end - today).days + 1)]):
            for g in res or []:
                if g["ts"] and t0 <= g["ts"] <= t1:
                    games.setdefault(g["eid"], g)
    tested = {l.strip("/") for l in leagues}
    games = [g for g in games.values() if (g.get("league") or "").strip("/") in tested]
    print(f"{len(games)} upcoming games in the 14 tested leagues, now .. {end}")

    def one(g):
        try:
            _, mk, _ = fetch_match_odds(g["eid"], "basketball", ["OU_1H", "OU_OT"], refresh=True)
        except Exception:
            return None
        return {**g, "h1": main_line(mk.get((2, 3))), "ft": main_line(mk.get((2, 1)))}

    with ThreadPoolExecutor(4) as ex:
        res = sorted([r for r in ex.map(one, games) if r], key=lambda r: r["ts"])

    evs = sporty_bb()
    rows = []
    for r in res:
        ko = dt.datetime.fromtimestamp(r["ts"], LAGOS)
        flag, notes = [], []
        for key, label, th in (("h1", "1st half", 0.05), ("ft", "full game", 0.10)):
            m = r[key]
            if not m:
                notes.append(f"{label}: no line")
                continue
            line, fc, fo, avg_u, nb = m
            mv = fo - fc  # + = moved toward Under
            notes.append(f"{label} {line:g}: Over {fo:.0%}->{fc:.0%} ({'toward Under' if mv > 0 else 'toward Over'} {abs(mv):.0%})")
            if mv >= th:
                flag.append((key, label, line, avg_u, mv))
            elif mv >= 0.03:
                flag.append((key, label + " (watch, not yet at threshold)", line, avg_u, mv))
        sp = ""
        if flag:
            near = [e for e in evs if abs(e.get("estimateStartTime", 0) / 1000 - r["ts"]) <= 3 * 3600]
            best = max(near, key=lambda e: sim(r["home"], e.get("homeTeamName")) + sim(r["away"], e.get("awayTeamName")), default=None)
            if best and sim(r["home"], best.get("homeTeamName")) + sim(r["away"], best.get("awayTeamName")) >= 1.4:
                sl = sporty_lines(best["eventId"])
                parts = []
                for key, label, line, avg_u, mv in flag:
                    p = sl.get(("68" if key == "h1" else "18", f"{line:g}", "Under"))
                    parts.append(f"{label} Under {line:g}: SportyBet {p or 'line not offered'} vs OP avg {avg_u:.2f}")
                sp = " | ".join(parts) + f" [SportyBet {best['eventId']}]"
            else:
                sp = "not on SportyBet yet"
        rows.append((ko, r, flag, notes, sp))
        tag = "UNDER" if any("watch" not in f[1] for f in flag) else ("watch" if flag else "     ")
        print(f"{tag} {ko:%a %d %H:%M} {r['league'].replace('basketball/', ''):<26} {r['home']} v {r['away']} | "
              + " | ".join(notes) + (f"\n        -> {sp}" if sp else ""))
    print("\nRules: UNDER = bet the Under at a price >= OP avg. 'watch' = moving, recheck nearer tip-off. Never the Over on a dropped line.")


if __name__ == "__main__":
    main()
