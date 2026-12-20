"""Book a batch from a scanner json (bk_points20 / fb_stats_picks output). No money is placed - share codes only.
Skips games already in reports/booked_*.json, games starting within 30 min, women's leagues; rechecks every price
(with retries for SportyBet's empty bot-check pages); vets with API-Basketball / API-Football; books ALL + 4-leg tickets.

  python book_batch.py <scan.json> <basketball|football> <n legs> <min model chance> <out.json>
"""
import datetime as dt, glob, json, re, sys, time
from pathlib import Path

from book_favs import http, apif_keys, apif_fixtures, sim
from bb_picks import apib_games

HERE = Path(__file__).parent


def price_now(r):
    d = {}
    for i in range(6):
        try:
            d = http(f"https://www.sportybet.com/api/ng/factsCenter/event?eventId={r['eventId']}&productId=3").get("data") or {}
        except Exception:
            d = {}
        if d.get("markets"):
            break
        time.sleep(4 + 3 * i)
    return next((float(o["odds"]) for m in d.get("markets") or [] if str(m.get("id")) == r["marketId"] and (m.get("specifier") or "") == (r["specifier"] or "")
                 for o in m.get("outcomes") or [] if o["id"] == r["outcomeId"] and o.get("isActive", 1)), None)


MIN_EV = 1.02  # value gate (user rule 2026-12-20): backtested win rate x live price must be >= this; see value_gate()


def value_gate(legs, min_ev=MIN_EV):
    """Research rule (reports/Proven basketball betting edges.md): a leg's break-even win rate is 1/price, so a leg is
    worth booking only if est (its backtested real win rate) x the live price >= min_ev (1.02 = 2% buffer for backtest
    error). Filters `legs` IN PLACE, so the caller's saved ticket matches the booked code. Legs with no `est` (no
    backtested win rate) are dropped too."""
    keep = []
    for r in legs:
        est, now = r.get("est"), r.get("now") or r.get("price")
        if est and now and est * float(now) < min_ev:
            print(f"  VALUE GATE dropped: {r.get('game', r.get('eventId'))[:40]} | {r.get('pick', '')[:30]} | win {est:.1%} x @{float(now):.2f}"
                  f" = {est * float(now):.3f} < {min_ev} (needs @{min_ev / est:.2f}+)")
            continue
        if not est:  # 2026-12-20: 9 such legs on Tier 1 tickets won 5 (55.6%): a leg with no backtest is never booked
            print(f"  VALUE GATE dropped: {r.get('game', r.get('eventId'))[:40]} | {r.get('pick', '')[:30]}: no backtested win rate")
            continue
        keep.append(r)
    legs[:] = keep
    return legs


def book(legs, min_ev=MIN_EV):
    value_gate(legs, min_ev)
    if not legs:
        print("  VALUE GATE: no leg left, nothing booked")
        return None, 1.0, 0
    sel = [{k: r[k] for k in ("eventId", "marketId", "specifier", "outcomeId")} for r in legs]
    c = None
    for i in range(4):
        try:
            c = (http("https://www.sportybet.com/api/ng/orders/share", data=json.dumps({"selections": sel}).encode()).get("data") or {}).get("shareCode")
        except Exception:
            pass
        if c:
            break
        time.sleep(4)
    o = 1.0
    for r in legs:
        o *= r["now"]
    return c, round(o, 2), len(legs)


def main():
    src, sport, n, minp, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), float(sys.argv[4]), sys.argv[5]
    booked = set()
    for f in glob.glob(str(HERE / "reports" / "booked_*.json")):
        booked |= set(re.findall(r"sr:match:\d+", open(f, encoding="utf-8").read()))
    cut = (dt.datetime.now() + dt.timedelta(minutes=30)).strftime("%Y-%m-%d %H:%M")
    L = [r for r in json.load(open(src)) if r["eventId"] not in booked and r["model"] >= minp and r["ko"] >= cut
         and not re.search(r"WNBL|Women", r.get("lg", ""))]
    L.sort(key=lambda r: -(r["model"] - r["book"]))
    keys, cache, ok = apif_keys(), {}, []
    for r in L:
        if len(ok) >= n:
            break
        r["now"] = price_now(r)
        if not r["now"]:
            print("  price gone:", r["game"]); continue
        day = r["ko"][:10]
        if day not in cache:
            cache[day] = (apib_games if sport == "basketball" else apif_fixtures)(day, keys)
        G = cache[day] or []
        h, a = r["game"].split(" v ", 1)
        f = max(G, key=lambda f: sim(h, f["teams"]["home"]["name"]) + sim(a, f["teams"]["away"]["name"]), default=None)
        s = f and sim(h, f["teams"]["home"]["name"]) + sim(a, f["teams"]["away"]["name"])
        st = f and (f["status"]["short"] if sport == "basketball" else f["fixture"]["status"]["short"])
        if not (s and s >= 1.2 and st == "NS"):
            print("  vet FAIL:", r["game"], "| best API match:", f and f["teams"]["home"]["name"], "v", f and f["teams"]["away"]["name"], st); continue
        r["vet"] = "OK " + f["league"]["name"]
        ok.append(r)
        time.sleep(1)
    ok.sort(key=lambda r: r["ko"])
    T = {"all": book(ok)}
    for i in range(0, len(ok), 4):
        T[f"T{i // 4 + 1}"] = book(ok[i:i + 4]); time.sleep(1)
    print(T)
    for i, r in enumerate(ok, 1):
        print(f"{i:2d} {r['ko'][5:]} {r['game'][:44]:<44} | {r['market'][:42]:<42} | {r['pick']:<12} @{r['now']:.2f} | {r['vet']}")
    json.dump({"tickets": T, "legs": ok}, open(out, "w"), indent=1)


if __name__ == "__main__":
    main()
