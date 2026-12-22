"""Live basketball alternative-line legs (totals, handicaps; full time incl OT and 1st half), from bk_alt_bt.py.

For each SportyBet line: SportyBet fair chance p = de-margined from the two prices of that line; real win rate =
reports/bk_alt_calib.json for (market, side, p-bin); est = lowest of all/TRAIN/TEST. Tier 1 = n >= 200, n_test >= 100,
est >= 0.82. A leg is kept only if price >= 1.20 and est x price >= 1.02 (value gate). One leg per game (highest
est x price). Markets: 225 O/U incl OT, 223 handicap incl OT, 68 1st half O/U, 66 1st half Asian handicap.
CAVEAT: the win rates come from OddsPortal books' prices; that SportyBet's alt lines are priced the same way is checked
only once its own price archive (from 20 Dec 2026) has 2-3 months of results.

    python bk_alt_picks.py [--to 2026-12-23] [--max 30] [--book]
"""
import argparse, datetime as dt, json, re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from book_favs import sporty_all, http, LAGOS
from book_batch import book, price_now

HERE = Path(__file__).parent
CAL = json.load(open(HERE / "reports" / "bk_alt_calib.json"))
MK = {"225": "FT total", "223": "FT handicap", "68": "1H total", "66": "1H handicap"}


BAR = 0.82


def tier1_est(mk, side, p):
    b = 0.70 + 0.02 * int((p - 0.70 + 1e-9) / 0.02)
    r = CAL.get(f"{mk}|{side}|{b:.2f}")
    if not r or r["n"] < 200 or (r["n_test"] or 0) < 100:
        return None
    est = min(x for x in (r["won"], r["train"], r["test"]) if x is not None)
    return est if est >= BAR else None


def detail(e):
    for i in range(4):
        try:
            d = http(f"https://www.sportybet.com/api/ng/factsCenter/event?eventId={e['eventId']}&productId=3").get("data") or {}
            if d.get("markets"):
                return e, d
        except Exception:
            pass
    return e, {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--to", default=str(dt.date.today() + dt.timedelta(days=1)))
    ap.add_argument("--max", type=int, default=30)
    ap.add_argument("--book", action="store_true")
    ap.add_argument("--min-price", type=float, default=1.20)
    ap.add_argument("--tier", type=int, default=1, help="2 = Tier 2 bar (real >= 78%%)")
    a = ap.parse_args()
    global BAR
    BAR = 0.82 if a.tier == 1 else 0.78
    end = dt.datetime.combine(dt.date.fromisoformat(a.to), dt.time(23, 59), LAGOS)
    now = dt.datetime.now(LAGOS) + dt.timedelta(minutes=20)
    evs = [e for e in sporty_all(2, "219") if now <= dt.datetime.fromtimestamp(e["estimateStartTime"] / 1000, LAGOS) <= end]
    print(f"{len(evs)} SportyBet basketball games to {a.to}")
    with ThreadPoolExecutor(6) as ex:
        det = list(ex.map(detail, evs))
    best, nlines = {}, 0
    for e, d in det:
        for m in d.get("markets") or []:
            mk = MK.get(str(m.get("id")))
            outs = [o for o in m.get("outcomes") or [] if o.get("odds") and o.get("isActive", 1)]
            if not mk or len(outs) != 2:
                continue
            spec = m.get("specifier") or ""
            v = re.search(r"(?:total|hcp)=(-?[\d.]+)", spec)
            if not v or abs(float(v.group(1)) * 2 % 2 - 1) > 1e-9:
                continue
            line = float(v.group(1))
            pr = [float(o["odds"]) for o in outs]
            inv = [1 / x for x in pr]
            for o, x, iv in zip(outs, pr, inv):
                p = iv / sum(inv)
                desc = o.get("desc") or ""
                if "total" in mk:
                    side = "Over" if desc.startswith("Over") else "Under" if desc.startswith("Under") else None
                else:  # SportyBet spec hcp = home handicap
                    if desc.startswith("Home"):
                        side = "home +" if line > 0 else "home -"
                    elif desc.startswith("Away"):
                        side = "away +" if line < 0 else "away -"
                    else:
                        side = None
                if not side or not 0.70 <= p < 0.94:
                    continue
                nlines += 1
                est = tier1_est(mk, side, p)
                if not est or x < a.min_price or est * x < 1.02:
                    continue
                r = {"eventId": e["eventId"], "marketId": str(m["id"]), "specifier": spec, "outcomeId": o["id"],
                     "sport": "basketball", "type": f"basketball {mk} {side}", "game": f"{e['homeTeamName']} v {e['awayTeamName']}",
                     "pick": f"{mk} {desc}", "tour": e["_tour"], "est": round(est, 3), "fair_sb": round(p, 3), "price": x,
                     "ko": dt.datetime.fromtimestamp(e["estimateStartTime"] / 1000, LAGOS).strftime("%a %H:%M")}
                if e["eventId"] not in best or est * x > best[e["eventId"]]["est"] * best[e["eventId"]]["price"]:
                    best[e["eventId"]] = r
    legs = sorted(best.values(), key=lambda r: -r["est"])
    print(f"{nlines} SportyBet lines checked; {len(legs)} games with a Tier 1 leg passing price >= 1.20 and value >= 1.02")
    for r in legs:
        r["now"] = price_now(r) or 0
    legs = [r for r in legs if r["now"] >= a.min_price and r["est"] * r["now"] >= 1.02][: a.max]
    ch = 1.0
    for r in legs:
        ch *= r["est"]
        print(f"  {r['ko']} {r['game'][:44]:44} {r['pick'][:32]:32} {r['now']:.2f}  real {r['est']:.1%}  value {r['est'] * r['now']:.3f}  [{r['tour']}]")
    res = {"legs": legs, "chance": ch}
    if legs:
        odds = 1.0
        for r in legs:
            odds *= r["now"]
        print(f"{len(legs)} legs, odds {odds:,.1f}, all-win chance 1 in {1 / ch:,.0f}")
    if a.book and legs:
        if 1 / ch > 4800:
            print("!! chance worse than 1 in 4,800 -> not booked")
        else:
            code, odds, n = book(legs)
            res.update(code=code, odds=odds)
            print(f"BOOKED {code}: {n} legs, odds {odds}")
    out = HERE / "reports" / f"bk_alt_picks{'_t2' if a.tier == 2 else ''}_{dt.date.today()}.json"
    out.write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
    print("saved", out)


if __name__ == "__main__":
    main()
