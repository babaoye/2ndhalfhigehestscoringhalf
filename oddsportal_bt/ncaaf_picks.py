"""NCAA college football (FBS) live favourite legs from the ncaaf_backtest.py models (reports/ncaaf_calib.json).

Markets scored (SportyBet American football; rules checked on the help page: Winner incl. OT counts overtime,
1st half markets are regulation-time halves):
  219 Winner (incl. overtime)  favourite   overall: Tier 1 from model 0.80 (spread model)
  64  1st Half - Draw No Bet   favourite   overall: Tier 1 from 0.80
  60  1st Half - 1X2           favourite   overall: Tier 1 from 0.85, Tier 2 from 0.75
Spread input: SportyBet's own 223 Handicap (incl. OT) ladder, the line where the home side's no-margin cover chance is 50%
(that is the "closing spread" the model was fitted on, read live). Tiers come from ncaaf_calib.json only.
BOWLS / PLAYOFF: the backtest has only 47 bowl games at model 0.80+ (83% win, TEST 20 games 75%), far below n >= 200,
so every postseason leg is capped at Tier 2 (and excluded if the bowl cell is below 78%). FCS games are not covered: skipped.
Live rules: price >= 1.20, model minus SportyBet probability in 0..0.15. One leg per match (the strongest).

  python ncaaf_picks.py [--to YYYY-MM-DD]  -> reports/extra_picks_ncaaf_{today}.json (today + tomorrow by default)
Books nothing.
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
import math
import re
import time
from pathlib import Path

from book_favs import LAGOS, http, sporty_all

HERE = Path(__file__).resolve().parent
CAL = json.load(open(HERE / "reports" / "ncaaf_calib.json", encoding="utf-8"))
W = CAL["meta"]["weights"]
OUT_KEYS = ["ko", "lg", "game", "market", "pick", "price", "book", "model", "est", "tier", "type", "sport",
            "eventId", "marketId", "specifier", "outcomeId"]
# SportyBet market -> (calib key prefix, weights key)
MKTS = {"219": ("Winner incl OT | favourite | spread", "spread"),
        "64": ("1st half DNB | favourite | h1_dnb", "h1_dnb"),
        "60": ("1st half 1X2 | favourite | h1_lead", "h1_lead")}
BANDS = [0.70, 0.75, 0.80, 0.85, 0.90]


def sig(x):
    return 1 / (1 + math.exp(-x))


def band_key(p):
    return None if p < 0.70 else f"{min(0.90, math.floor(p * 20 + 1e-9) / 20):.2f}"


def fair_home_line(markets):
    """home handicap h where SportyBet's no-margin P(home covers h) = 0.5 (negative = home favourite)."""
    pts = []
    for m in markets:
        if str(m.get("id")) != "223":
            continue
        mm = re.search(r"hcp=(-?[\d.]+)", m.get("specifier") or "")
        if not mm:
            continue
        for o in m.get("outcomes") or []:
            if o.get("desc", "").startswith("Home") and o.get("probability"):
                pts.append((float(mm.group(1)), float(o["probability"])))
    pts.sort()
    if len(pts) < 2:
        return None
    for (h1, p1), (h2, p2) in zip(pts, pts[1:]):
        if (p1 - 0.5) * (p2 - 0.5) <= 0 and p2 != p1:
            return h1 + (0.5 - p1) * (h2 - h1) / (p2 - p1)
    (h1, p1), (h2, p2) = (pts[0], pts[1]) if abs(pts[0][1] - 0.5) < abs(pts[-1][1] - 0.5) else (pts[-2], pts[-1])
    return h1 + (0.5 - p1) * (h2 - h1) / (p2 - p1) if p2 != p1 else None


def tier_of(mid, p, bowl):
    key = MKTS[mid][0]
    rec, rb = CAL["markets"][f"{key} | all"], CAL["markets"][f"{key} | bowls"]
    bk = band_key(p)
    if bk is None:
        return None, 0, "below 0.70"
    b = rec["bands"][bk]
    t1, t2 = rec.get("tier1_from"), rec.get("tier2_from")
    tier = 1 if (t1 and p >= t1["threshold"]) else 2 if (t2 and p >= t2["threshold"]) else None
    why = f"band {bk}: n={b['n']} win={b['win']} (TEST {b['win_test']}, n={b['n_test']})"
    if tier and bowl:
        sub = [rb["bands"][f"{x:.2f}"] for x in BANDS if x >= float(bk)]
        n = sum(s["n"] for s in sub)
        w = sum(s["n"] * (s["win"] or 0) for s in sub) / n if n else 0
        why += f"; bowl cell {bk}+: n={n} win={w:.3f} -> Tier 2 cap (n < 200)"
        tier = 2 if (n >= 20 and w >= 0.78) else None
    return tier, b["win"], why


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--to", default=str(dt.datetime.now(LAGOS).date() + dt.timedelta(days=1)))
    a = ap.parse_args()
    today = dt.datetime.now(LAGOS).date()
    end = dt.datetime.combine(dt.date.fromisoformat(a.to), dt.time(23, 59), tzinfo=LAGOS).timestamp()
    now = time.time() + 10 * 60
    evs = [e for e in sporty_all(16, "1") if "NCAA" in e.get("_tour", "") and now <= e.get("estimateStartTime", 0) / 1000 <= end]
    print(f"{len(evs)} NCAA games on SportyBet now..{a.to}")
    legs, skipped, seen = [], collections.Counter(), []
    for e in evs:
        tour, hn, an = e.get("_tour", ""), e.get("homeTeamName", ""), e.get("awayTeamName", "")
        if "FBS" not in tour:
            skipped["not FBS (no backtest)"] += 1
            continue
        bowl = "Post Season" in tour or "Bowl" in tour or "Playoff" in tour
        d = http(f"https://www.sportybet.com/api/ng/factsCenter/event?eventId={e['eventId']}&productId=3").get("data") or {}
        mk = d.get("markets") or []
        h = fair_home_line(mk)
        if h is None:
            skipped["no handicap ladder"] += 1
            continue
        fav_home, line = h < 0, abs(h)
        cands = []
        for m in mk:
            mid = str(m.get("id"))
            if mid not in MKTS:
                continue
            wk = W[MKTS[mid][1]]
            pm = sig(wk[0] + wk[1] * line)
            for o in m.get("outcomes") or []:
                desc = o.get("desc", "")
                if desc != ("Home" if fav_home else "Away") or not (o.get("odds") and o.get("probability")):
                    continue
                price, sp = float(o["odds"]), float(o["probability"])
                seen.append((hn, an, mid, desc, price, round(sp, 3), round(pm, 3), round(h, 2)))
                if pm < 0.70:
                    continue
                if price < 1.20:
                    skipped["price below 1.20"] += 1
                    continue
                if not (0 <= pm - sp <= 0.15):
                    skipped["model below SportyBet" if pm < sp else "model > 15 pts above SportyBet"] += 1
                    continue
                tr, est, why = tier_of(mid, pm, bowl)
                if not tr:
                    skipped[f"not validated ({MKTS[mid][0].split(' |')[0]})"] += 1
                    continue
                team = hn if fav_home else an
                cands.append({"ko": dt.datetime.fromtimestamp(e["estimateStartTime"] / 1000, LAGOS).strftime("%Y-%m-%d %H:%M"),
                              "lg": tour, "game": f"{hn} v {an}", "market": m.get("desc"), "pick": f"{desc} ({team})",
                              "price": price, "book": round(sp, 4), "model": round(pm, 4), "est": est, "tier": tr,
                              "type": f"ncaaf {MKTS[mid][0].split(' | ')[0]} favourite", "sport": "american football",
                              "eventId": e["eventId"], "marketId": mid, "specifier": m.get("specifier") or "",
                              "outcomeId": str(o["id"]), "_why": why})
        if cands:
            cands.sort(key=lambda r: (r["tier"], -r["est"], -r["price"]))
            legs.append(cands[0])
            skipped["extra legs in same match dropped"] += len(cands) - 1
        time.sleep(0.3)
    print("\nfavourite selections seen (home, away, market, side, price, SportyBet prob, model, fair home line):")
    for s in seen:
        print("  ", s)
    print(f"\n{len(legs)} legs | skipped: {dict(skipped)}")
    for r in legs:
        print(f"  T{r['tier']} {r['ko']} {r['game']} | {r['market']} {r['pick']} @{r['price']} model {r['model']:.3f} "
              f"SB {r['book']:.3f} | {r['_why']}")
    path = HERE / "reports" / f"extra_picks_ncaaf_{today}.json"
    path.write_text(json.dumps([{k: r[k] for k in OUT_KEYS} for r in legs], indent=1))
    print(f"-> {path}")


if __name__ == "__main__":
    main()
