"""Live legs: cricket "Xth innings - <player> to score 50: No" (SportyBet 662), tested in cricket_more_bt.py.

Model = the player's 50+ rate over his last 40 T20 innings batted (Cricsheet, all men's T20 comps on disk),
shrunk: (fifties + 1) / (innings + 10), needs >= 10 innings. p(No) = 1 - rate.
est = backtest band's real rate (worse of all / TEST, reports/cricket_more_calib.json). Keeps a leg only if the band
passed the tier and est x price >= 1.02. If the player does not bat, SportyBet's rule is not stated (checked 22 Dec).

  python cricket_more_picks.py [--tier 1|2] [--book]   -> reports/cricket_more_picks{_t2}_{date}.json
"""
import argparse, collections, datetime as dt, json, re
from pathlib import Path

from book_favs import http, sporty_all
import cricket_more_bt as C

HERE = Path(__file__).parent
CAL = json.load(open(HERE / "reports" / "cricket_more_calib.json"))["markets"]["player 50 No"]


def histories():
    pl = collections.defaultdict(lambda: collections.deque(maxlen=40))
    team_of = collections.defaultdict(set)
    last = None
    for m in C.load():
        for i in m["inns"]:
            for p in m["xi"].get(i["team"], []):
                team_of[p].add(i["team"])
                if p in i["bat"]:
                    pl[p].append(int(i["bat"][p] >= 50))
        last = m["date"]
    return pl, team_of, last


def norm(s):
    return re.sub(r"[^a-z]", "", s.lower())


def find(name, team, pl, team_of):
    """SportyBet 'Surname, First' -> Cricsheet 'FI Surname'. Prefer players seen for this team."""
    if "," not in name:
        return None
    sur, first = [x.strip() for x in name.split(",", 1)]
    c = [p for p in pl if norm(p.split(" ", 1)[-1]) == norm(sur) and p[:1].upper() == first[:1].upper()]
    if len(c) > 1:
        t = [p for p in c if any(norm(team)[:6] in norm(x) for x in team_of[p])]
        c = t or c
    return c[0] if len(c) == 1 else None


def est_for(p, tier):
    start = CAL["T1_from"] if tier == 1 else (CAL["T2_from"] or CAL["T1_from"])
    if not start or p < float(start):
        return None
    b = CAL["bands"].get(C.band(p))
    if not b or b["n"] < 200:
        return None
    return min(b["won"] / b["n"], b["test_won"] / b["test_n"] if b["test_n"] >= 50 else 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tier", type=int, default=1)
    ap.add_argument("--book", action="store_true")
    a = ap.parse_args()
    pl, team_of, last = histories()
    print(f"Cricsheet history to {last:%Y-%m-%d}, {len(pl)} players", flush=True)
    now = dt.datetime.now().timestamp() * 1000
    evs = [e for e in sporty_all(21, "1") if not re.search(r"srl|simulated", e["_tour"], re.I)
           and now < e["estimateStartTime"] < now + 48 * 3600e3]
    legs, miss = [], []
    for e in evs:
        d = http(f"https://www.sportybet.com/api/ng/factsCenter/event?eventId={e['eventId']}&productId=3")["data"]
        for m in d.get("markets", []):
            if m["id"] != "662" or "maxovers=20" not in (m.get("specifier") or ""):
                continue
            nm = re.search(r"innings - (.+?) to score (\d+)", m.get("desc") or "")
            if not nm or nm.group(2) != "50":
                continue
            for o in m["outcomes"]:
                if o["desc"] != "No" or str(o.get("isActive", 1)) == "0":
                    continue
                player = nm.group(1)
                team = e["homeTeamName"]  # team unknown from the market; try both
                cs = find(player, e["homeTeamName"], pl, team_of) or find(player, e["awayTeamName"], pl, team_of)
                if not cs:
                    miss.append(player); continue
                h = pl[cs]
                if len(h) < 10:
                    miss.append(f"{player} (<10 inns)"); continue
                p = 1 - (sum(h) + 1) / (len(h) + 10)
                price = float(o["odds"])
                est = est_for(p, a.tier)
                row = {"eventId": e["eventId"], "game": f"{e['homeTeamName']} v {e['awayTeamName']}", "tour": e["_tour"],
                       "start": e["estimateStartTime"], "marketId": m["id"], "specifier": m.get("specifier") or "",
                       "outcomeId": o["id"], "market": m.get("desc"), "pick": "No", "player": cs,
                       "inns": len(h), "fifties": sum(h), "p": round(p, 4), "price": price,
                       "est": est and round(est, 4), "value": est and round(est * price, 3), "tier": a.tier}
                print(f"  {player:24} -> {cs:18} {sum(h):2}/{len(h):2} 50s  p(No) {p:.3f} @{price:<5} est {est or 0:.3f} val {(est or 0) * price:.3f}")
                if est and est * price >= 1.02 and (a.tier != 1 or est >= .82):
                    legs.append(row)
    best = {}
    for x in sorted(legs, key=lambda x: (-x["est"], -x["value"])):
        best.setdefault(x["eventId"], x)
    picks = sorted(best.values(), key=lambda x: -x["est"])
    day = dt.date.today().isoformat()
    f = HERE / "reports" / f"cricket_more_picks{'' if a.tier == 1 else '_t2'}_{day}.json"
    f.write_text(json.dumps({"all_legs": legs, "picks": picks, "unmatched": miss}, indent=1))
    print(f"unmatched names: {len(miss)}  {miss[:12]}")
    print(f"{len(legs)} legs pass, {len(picks)} games (one leg per game) -> {f.name}")
    for x in picks:
        print(f"  {x['game']:44} {x['market'][:45]:45} No @{x['price']} est {x['est']:.3f} val {x['value']:.3f}")
    if a.book and picks:
        import book_batch
        print(book_batch.book(picks))


if __name__ == "__main__":
    main()
