"""Live darts legs for the tickets: SportyBet 384 Total 180s, 385/386 player total 180s, 1264 "170 checkout: No".
Same model and the SAME fitted parameters as darts_backtest.py (reports/darts_calib.json); tiers come ONLY from that
backtest. Nothing is refitted here.

Tier of a leg = the strictest of:
  1. the market's overall result: model >= the market's threshold, and that band wins >= 82% (Tier 1) / 78% (Tier 2)
     overall (n >= 200) and in TEST (n_test >= 100), as in darts_calib.json (home and away use their OWN markets:
     away Over only passes from 0.85).
  2. the competition + format cell for that band: the World Championship by format (wc_bands: setsFT3 = first to
     3 sets, setsFT4+ = later rounds); other events from by_competition_80plus. A cell with n < 200 can't
     confirm Tier 1, so the leg is capped at Tier 2 (rule: >= 200 games per band). A cell whose TEST (n_test >= 100) is
     below the bar is capped too.
  3. the live rules: model 0-15 points above SportyBet's own no-margin chance (the outcome's `probability`), price >= 1.20.
Only one leg per match reaches a ticket (longshot keys legs by eventId), so correlated 180s legs are never stacked.

Formats: only events whose format the backtest validated are scored. Today that is the PDC World Championship (sets of
first to 3 legs, the deciding set won by 2; the number of sets from market 532's bestof). Other events are printed and
skipped until their format is wired (leg-format events need setfmt=False and the leg target from SportyBet).
Players: Flashscore short names ("Littler L."); a short name shared by two SportyBet players, or a player with no
covered history, is skipped and never guessed.

  python darts_picks.py [--to YYYY-MM-DD] [--min-price 1.20] [--debug]   -> reports/darts_picks_{today}.json (read by longshot.py)
Refresh the data first when new matches were played:  python collect_darts_fs.py collect --group tv
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
import math
import re
import sqlite3
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

import darts_backtest as DB_
from book_favs import LAGOS, http, sporty_all

HERE = Path(__file__).resolve().parent
CAL = json.load(open(HERE / "reports" / "darts_calib.json", encoding="utf-8"))
META, MK = CAL["meta"], CAL["markets"]
# SportyBet tournament -> (Flashscore slug, sets to win a set, deciding set won by 2)
TOURS = {"PDC World Championship": ("world/pdc-world-championship", 3, True)}
KEY = {"384": "384 total 180s", "385": "385 home 180s", "386": "386 away 180s"}


def band_key(p: float) -> str | None:
    if p < 0.70:
        return None
    return str(min(0.9, math.floor(p * 20 + 1e-9) / 20))


def tier_of(key: str, p: float, slug: str, fmt: str) -> tuple:
    """(tier, est, why) from darts_calib.json only."""
    info = MK.get(key) or {}
    thr = info.get("threshold")
    if not info.get("tier", "").startswith("Tier") or thr is None or p < thr:
        return None, 0.0, "below the market's threshold / market not passed"
    bk = band_key(p)
    b = (info.get("bands") or {}).get(bk) or {}
    if b.get("n", 0) < 200:
        return None, 0.0, "band too small"
    est = b["win"]
    tier = 1 if (est >= 0.82 and info["tier"] == "Tier 1") else 2 if est >= 0.78 else None
    if b.get("n_test", 0) >= 100 and b.get("win_test") is not None:
        if b["win_test"] < 0.82 and tier == 1:
            tier = 2 if b["win_test"] >= 0.78 else None
    # competition + format cell
    if slug == "world/pdc-world-championship":
        c = ((info.get("wc_bands") or {}).get(fmt) or {}).get(bk) or {}
    else:
        c = (info.get("by_competition_80plus") or {}).get(f"{slug} {fmt}") or {}
    cn, cw = c.get("n", 0), c.get("win")
    why = f"cell {fmt} {bk}: n={cn} win={cw}"
    if cn >= 50 and cw is not None:
        est = min(est, cw)
    if cn < 200:
        tier = 2 if (tier and est >= 0.78) else None
        why += " (cell < 200: Tier 2 cap)"
    elif cw is not None:
        tier = 1 if (tier == 1 and cw >= 0.82) else 2 if (tier and cw >= 0.78) else None
    if c.get("n_test", 0) >= 100 and c.get("win_test") is not None and c["win_test"] < 0.82 and tier == 1:
        tier = 2 if c["win_test"] >= 0.78 else None
    return tier, est, why


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--to", default=str(dt.date.today() + dt.timedelta(days=2)))
    ap.add_argument("--min-price", type=float, default=1.20, help="user rule: 1.20; lower only to inspect")
    ap.add_argument("--debug", action="store_true")
    a = ap.parse_args()

    D = DB_.load()
    D, state = DB_.pass1(D)
    elo, w180, wl = state["elo"], state["w180"], state["wlegs"]
    a_leg, coef, b, alpha = META["a_leg"], np.array(META["prior"]), np.array(META["glm"]), META["alpha"]
    co_rate = float(META["co170_rate"]["0.0"])

    con = sqlite3.connect(DB_.DB)
    ids = {}
    for (name,) in con.execute("SELECT home FROM darts_matches UNION SELECT away FROM darts_matches"):
        ids[DB_._key(name)] = name
    end = dt.datetime.combine(dt.date.fromisoformat(a.to), dt.time(23, 59)).timestamp()
    now = time.time() + 30 * 60
    evs = [e for e in sporty_all(22) if now <= e.get("estimateStartTime", 0) / 1000 <= end]
    full = defaultdict(set)
    for e in evs:
        for n in (e.get("homeTeamName", ""), e.get("awayTeamName", "")):
            full[DB_._key(n)].add(n)
    clash = {k for k, v in full.items() if len(v) > 1}
    print(f"{len(evs)} darts matches on SportyBet now..{a.to}" + (f"; ambiguous short names skipped: {sorted(clash)}" if clash else ""))

    legs, skipped = [], collections.Counter()
    for e in evs:
        tour = next((v for k, v in TOURS.items() if k in e.get("_tour", "")), None)
        hn, an = e.get("homeTeamName", ""), e.get("awayTeamName", "")
        if not tour:
            skipped[f"event format not wired: {e.get('_tour')}"] += 1
            continue
        slug, set_T, by2 = tour
        h = None if DB_._key(hn) in clash else ids.get(DB_._key(hn))
        aw = None if DB_._key(an) in clash else ids.get(DB_._key(an))
        if not (h and aw) or w180.get(h) is None or w180.get(aw) is None:
            skipped["player not matched or no 180s history"] += 1
            print(f"  skip {hn} v {an}: player {bool(h)}/{bool(aw)}")
            continue
        d = http(f"https://www.sportybet.com/api/ng/factsCenter/event?eventId={e['eventId']}&productId=3").get("data") or {}
        T = None
        for m in d.get("markets") or []:
            mm = re.search(r"bestof:(\d+)", m.get("specifier") or "")
            if str(m.get("id")) == "532" and mm:
                T = (int(mm.group(1)) + 1) // 2
        if not T:
            skipped["no sets format (market 532) on SportyBet"] += 1
            continue
        fmt = f"setsFT{T}"
        p = 1 / (1 + 10 ** (-a_leg * (elo.get(h, 1500) - elo.get(aw, 1500)) / 400))
        legs_pmf, sets_pmf, set1_pmf = DB_.match_dist(round(p, 3), T, True, set_T, by2)
        lam = []
        for me, op in ((h, aw), (aw, h)):
            P = pd.DataFrame({"w180": [w180.get(me, 0)], "wl": [wl.get(me, 0)], "elo": [elo.get(me, 1500)],
                              "elo_o": [elo.get(op, 1500)], "modus": [0.0], "setfmt": [1.0]})
            lam.append(float(np.exp(DB_.design(P, coef) @ b)[0]))
        ph, pa, pt, _most = DB_.predict_match(legs_pmf, lam[0], lam[1], alpha)
        for m in d.get("markets") or []:
            mid, spec = str(m.get("id")), m.get("specifier") or ""
            mt = re.search(r"total=([\d.]+)", spec)
            for o in m.get("outcomes") or []:
                if not (o.get("odds") and o.get("probability") and o.get("isActive", 1)):
                    continue
                price, sp, desc = float(o["odds"]), float(o["probability"]), o.get("desc", "")
                if mid in KEY and mt:
                    line = float(mt.group(1))
                    pmf = {"384": pt, "385": ph, "386": pa}[mid]
                    po = float(pmf[int(line + 0.5):].sum() / pmf.sum())
                    side = "Over" if desc.startswith("Over") else "Under"
                    mp, key = (po if side == "Over" else 1 - po), f"{KEY[mid]} | {side}"
                elif mid == "1264" and desc == "No":
                    mp, key = float(sum(v * math.exp(-co_rate * k) for k, v in legs_pmf.items())), "1264 170 checkout | No"
                else:
                    continue
                if a.debug and mp >= 0.75:
                    print(f"    DBG {hn} v {an} | {m.get('desc')} {spec} {desc} @{price} model {mp:.3f} Sporty {sp:.3f}")
                if mp < 0.80:
                    continue
                if price < a.min_price:
                    skipped["price below 1.20"] += 1
                    continue
                if not (0 <= mp - sp <= 0.15):
                    skipped["model more than 15 pts above SportyBet" if mp > sp else "model below SportyBet"] += 1
                    continue
                tr, est, why = tier_of(key, mp, slug, fmt)
                if not tr:
                    skipped[f"not validated ({key.split(' | ')[0]})"] += 1
                    continue
                legs.append({"ko": dt.datetime.fromtimestamp(e["estimateStartTime"] / 1000, LAGOS).strftime("%Y-%m-%d %H:%M"),
                             "lg": e["_tour"], "game": f"{hn} v {an}", "market": m.get("desc"), "pick": desc,
                             "price": price, "book": sp, "model": mp, "est": est, "tier": tr, "why": why,
                             "type": f"darts {key}", "sport": "darts", "eventId": e["eventId"], "marketId": mid,
                             "specifier": spec, "outcomeId": o["id"]})
        time.sleep(0.3)
    legs.sort(key=lambda r: (r["tier"], -r["est"]))
    print(f"{len(legs)} legs | Tier 1: {sum(r['tier'] == 1 for r in legs)} | Tier 2: {sum(r['tier'] == 2 for r in legs)}"
          f" | skipped: {dict(skipped)}\n")
    for r in legs:
        print(f"  T{r['tier']} {r['ko'][5:]} {r['game'][:34]:34} | {r['pick'][:34]:34} @{r['price']:.2f} | model {r['model']:.0%} "
              f"SportyBet {r['book']:.0%} | backtest {r['est']:.1%} | {r['why']}")
    (HERE / "reports" / f"darts_picks_{dt.date.today()}.json").write_text(json.dumps(legs, indent=1))


if __name__ == "__main__":
    main()
