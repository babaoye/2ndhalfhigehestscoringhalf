"""Live NBA player milestone legs (points / rebounds / assists "X+") from StatsInsider projections + si_props_calib.json.

For each SportyBet player milestone (markets 768 points, 772 rebounds, 770 assists): r = k / StatsInsider projection,
est = lowest of TRAIN / TEST real hit rate for (stat, projection size, r bin). Tier 1 = n >= 200 in both periods and
est >= 0.82; kept only if est x price >= 1.02. One leg per game (best est x price).
SportyBet voids a player market if the player does not take part (verified rule).

    python si_props_picks.py [--season 2026] [--rounds 63 64] [--tier 1] [--book]
"""
import argparse, datetime as dt, json, re
from pathlib import Path

from book_favs import sporty_all, http, sim, LAGOS
from book_batch import book, price_now
from si_collect import get
from si_props_bt import size, key

HERE = Path(__file__).parent
CAL = json.load(open(HERE / "reports" / "si_props_calib.json"))
MK = {"768": "points", "772": "rebounds", "770": "assists"}


def est_of(stat, proj, k, bar):
    r = k / proj
    b = round(0.05 * int(r / 0.05), 2)
    c = CAL.get(f"{stat}|{size(stat, proj)}|{b:.2f}")
    if not c or c["n_train"] < 200 or c["n_test"] < 200:
        return None
    e = min(c["train"], c["test"])
    return e if e >= bar else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--season", type=int, default=2026)
    ap.add_argument("--rounds", type=int, nargs="+", required=True)
    ap.add_argument("--tier", type=int, default=1, help="1, 2, or 0 = VALUE ticket (any hit rate, value >= --min-value)")
    ap.add_argument("--min-value", type=float, default=1.02)
    ap.add_argument("--book", action="store_true")
    a = ap.parse_args()
    bar = {1: 0.82, 2: 0.78, 0: 0.0}[a.tier]
    si = [m for r in a.rounds for m in (get("NBA", a.season, r) or [])]
    print(f"StatsInsider: {len(si)} NBA games in rounds {a.rounds}")
    sb = [e for e in sporty_all(2, "219") if e["_tour"].startswith("USA - NBA")]
    print(f"SportyBet: {len(sb)} NBA games")
    now = dt.datetime.now(LAGOS).timestamp() + 1200
    legs = []
    for e in sb:
        if e["estimateStartTime"] / 1000 < now:
            continue
        m = max(si, key=lambda m: sim(m["MatchData"]["HomeTeam"]["Nickname"], e["homeTeamName"]) + sim(m["MatchData"]["AwayTeam"]["Nickname"], e["awayTeamName"]), default=None)
        if not m or sim(m["MatchData"]["HomeTeam"]["Nickname"], e["homeTeamName"]) + sim(m["MatchData"]["AwayTeam"]["Nickname"], e["awayTeamName"]) < 1.6:
            print(f"  no StatsInsider game for {e['homeTeamName']} v {e['awayTeamName']}"); continue
        proj = {}
        for side in ("home", "away"):
            for p in (m["PreData"].get("projectedBoxScore") or {}).get(side) or []:
                proj[key(p["first_name"], p["last_name"])] = p
        d = http(f"https://www.sportybet.com/api/ng/factsCenter/event?eventId={e['eventId']}&productId=3").get("data") or {}
        best, shown = None, 0
        for mk in d.get("markets") or []:
            stat = MK.get(str(mk.get("id")))
            if not stat:
                continue
            for o in mk.get("outcomes") or []:
                x = re.match(r"(.+?), (.+?) (\d+)\+$", o.get("desc") or "")
                if not x or not o.get("odds"):
                    continue
                p = proj.get(key(x.group(2), x.group(1)))
                if not p or not p.get(stat):
                    continue
                k, price, pv = int(x.group(3)), float(o["odds"]), p[stat]
                est = est_of(stat, pv, k, 0.0)
                if est is None:
                    continue
                ok = est >= bar and est * price >= a.min_value
                if ok or (est * price >= 0.97 and shown < 4):
                    shown += 1
                    print(f"  {'PASS' if ok else 'near'} {e['homeTeamName'][:14]:14} {o['desc'][:28]:28} {stat[:3]} proj {pv:5.1f}  price {price:.2f}  real {est:.1%}  value {est * price:.3f}")
                if ok:
                    r = {"eventId": e["eventId"], "marketId": str(mk["id"]), "specifier": mk.get("specifier") or "", "outcomeId": o["id"],
                         "sport": "basketball", "type": f"basketball player {stat}", "game": f"{e['homeTeamName']} v {e['awayTeamName']}",
                         "pick": o["desc"], "tour": e["_tour"], "proj": round(pv, 1), "est": round(est, 3), "price": price}
                    if not best or (est, est * price) > (best["est"], best["est"] * best["price"]):
                        best = r
        if best:
            legs.append(best)
    for r in legs:
        r["now"] = price_now(r) or 0
    legs = [r for r in legs if r["est"] * r["now"] >= a.min_value][:30]
    ch = 1.0
    for r in legs:
        ch *= r["est"]
    print(f"\n{len(legs)} legs ({'VALUE' if a.tier == 0 else f'Tier {a.tier}'}), all-win chance {ch:.1%}")
    res = {"legs": legs}
    if a.book and legs:
        code, odds, n = book(legs)
        res.update(code=code, odds=odds)
        print(f"BOOKED {code}: {n} legs, odds {odds}")
    out = HERE / "reports" / f"si_props_picks{ {1: '', 2: '_t2', 0: '_value'}[a.tier] }_{dt.date.today()}.json"
    out.write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
    print("saved", out)


if __name__ == "__main__":
    main()
