"""Basketball points picks (opinion, NOT a tested edge): one leg per SportyBet game, today..--to.

Markets: full-game total incl. OT (225), 1st-half total (68), home/away team total incl. OT (227/228),
home/away team 1st-half total (69/70).  Model = each team's this-season averages (OddsPortal results):
  game/half total mu = (home scored + away allowed)/2 + (away scored + home allowed)/2
  team total mu      = (team scored + opponent allowed)/2,  sd from the teams' own game-to-game spread.
Leg kept when price 1.20..1.60, model chance >= 75%, 3-15 pts above SportyBet de-vigged chance.
Best leg per game (largest model margin), top --n games.

  python bk_points20.py --to 2026-12-06 [--n 20] [--book]
"""
import argparse, collections, datetime as dt, json, math, os, re, sqlite3, statistics, time
from pathlib import Path

from book_favs import sporty_all, http, sim, norm, LAGOS

HERE = Path(__file__).parent
SKIP = re.compile(r"women|wnba|u1\d|u2\d|youth|junior|esports|ebasket|srl|simulated|2k|reserve", re.I)


def sporty_bb():
    return sporty_all(2, "219", (132,))


def Phi(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def history():
    con = sqlite3.connect(HERE / "op_backtest.db")
    since = int(dt.datetime(2026, 9, 1).timestamp())
    T = collections.defaultdict(list)  # team -> [(ft_for, ft_against, h1_for, h1_against)]
    for h, a, fh, fa, p in con.execute("SELECT home, away, ft_h, ft_a, partial FROM matches WHERE sport='basketball' AND ts>=? AND ft_h IS NOT NULL ORDER BY ts", (since,)):
        q = [(int(x), int(y)) for x, y in re.findall(r"(\d+):(\d+)", p or "")]
        if len(q) < 4:
            continue
        h1h, h1a = q[0][0] + q[1][0], q[0][1] + q[1][1]
        T[h].append((fh, fa, h1h, h1a)); T[a].append((fa, fh, h1a, h1h))
    return T


def find(T, name):
    best = max(T, key=lambda t: sim(name, t))
    return best if sim(name, best) >= 0.8 else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--to", default=str(dt.date.today() + dt.timedelta(days=3)))
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--book", action="store_true")
    a = ap.parse_args()
    end = dt.datetime.combine(dt.date.fromisoformat(a.to), dt.time(23, 59)).timestamp()
    now = time.time() + 20 * 60
    T = history()
    evs = [e for e in sporty_bb() if now <= e.get("estimateStartTime", 0) / 1000 <= end and not SKIP.search(e.get("_tour", ""))]
    print(f"{len(evs)} SportyBet basketball games now..{a.to}; {len(T)} teams with this-season history")
    legs = []
    for e in evs:
        th, ta = find(T, e["homeTeamName"]), find(T, e["awayTeamName"])
        if not th or not ta or len(T[th]) < 6 or len(T[ta]) < 6:
            continue
        H, A = T[th][-12:], T[ta][-12:]
        m = lambda L, i: statistics.mean(x[i] for x in L)
        sd = lambda L: statistics.pstdev(L)
        mods = {  # market id -> (mu, sd)
            "225": (m(H, 0) / 2 + m(A, 1) / 2 + m(A, 0) / 2 + m(H, 1) / 2, max(sd([x[0] + x[1] for x in H + A]), 13)),
            "68": (m(H, 2) / 2 + m(A, 3) / 2 + m(A, 2) / 2 + m(H, 3) / 2, max(sd([x[2] + x[3] for x in H + A]), 9)),
            "227": ((m(H, 0) + m(A, 1)) / 2, max(sd([x[0] for x in H]), 8)),
            "228": ((m(A, 0) + m(H, 1)) / 2, max(sd([x[0] for x in A]), 8)),
            "69": ((m(H, 2) + m(A, 3)) / 2, max(sd([x[2] for x in H]), 5.5)),
            "70": ((m(A, 2) + m(H, 3)) / 2, max(sd([x[2] for x in A]), 5.5)),
        }
        try:
            d = http(f"https://www.sportybet.com/api/ng/factsCenter/event?eventId={e['eventId']}&productId=3").get("data") or {}
        except Exception:
            continue
        best = None
        for mk in d.get("markets") or []:
            mid = str(mk.get("id"))
            if mid not in mods or not (mk.get("specifier") or "").startswith("total=") or (os.environ.get("BK_ONLY") and mid not in os.environ["BK_ONLY"].split(",")):
                continue
            line = float(mk["specifier"][6:].split("|")[0])
            oc = {o["desc"].split()[0]: o for o in mk.get("outcomes") or [] if o.get("odds") and o.get("isActive", 1)}
            if "Over" not in oc or "Under" not in oc:
                continue
            po, pu = float(oc["Over"]["odds"]), float(oc["Under"]["odds"])
            fo = (1 / po) / (1 / po + 1 / pu)
            mu, s = mods[mid]
            pm = 1 - Phi((line - mu) / s)
            for side, price, pb, pmod in (("Over", po, fo, pm), ("Under", pu, 1 - fo, 1 - pm)):
                if 1.20 <= price <= 1.70 and pmod >= float(os.environ.get("BK_MINP", 0.70)) and float(os.environ.get("BK_MINGAP", 0.02)) <= pmod - pb <= 0.15:
                    c = {"ko": dt.datetime.fromtimestamp(e["estimateStartTime"] / 1000, LAGOS), "lg": e["_tour"],
                         "game": f"{e['homeTeamName']} v {e['awayTeamName']}", "market": mk.get("desc") or mid,
                         "pick": f"{side} {line:g}", "price": price, "book": pb, "model": pmod, "mu": mu,
                         "eventId": e["eventId"], "marketId": mid, "specifier": mk["specifier"], "outcomeId": oc[side]["id"]}
                    if best is None or pmod - pb > best["model"] - best["book"]:
                        best = c
        if best:
            legs.append(best)
    legs.sort(key=lambda r: -(r["model"] - r["book"]))
    top = sorted(legs[:a.n], key=lambda r: r["ko"])
    print(f"{len(legs)} games with a qualifying leg; showing {len(top)}\n")
    odds = 1.0; pw = 1.0; pb = 1.0
    for i, r in enumerate(top, 1):
        odds *= r["price"]; pw *= r["model"]; pb *= r["book"]
        print(f"{i:2d} {r['ko']:%a %d %H:%M} {r['game'][:44]:<44} {r['lg'][:28]:<28} | {r['market'][:40]:<40} {r['pick']:<12} @{r['price']:.2f} "
              f"| book {r['book']:.0%} model {r['model']:.0%} (avg {r['mu']:.0f})")
    if top:
        print(f"\nall {len(top)}: odds {odds:,.1f} | chance all win: bookies {pb:.1%}, my averages {pw:.1%}")
    out = HERE / "reports" / f"bk_points20_{dt.date.today()}{os.environ.get('BK_TAG', '')}.json"
    out.write_text(json.dumps([{**r, "ko": f"{r['ko']:%Y-%m-%d %H:%M}"} for r in top], indent=1))
    if a.book and top:
        sel = [{"eventId": r["eventId"], "marketId": r["marketId"], "specifier": r["specifier"], "outcomeId": r["outcomeId"]} for r in top]
        res = http("https://www.sportybet.com/api/ng/orders/share", data=json.dumps({"selections": sel}).encode())
        print("\nSportyBet code:", (res.get("data") or {}).get("shareCode"), res.get("message"))


if __name__ == "__main__":
    main()
