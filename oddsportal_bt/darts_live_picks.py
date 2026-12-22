"""Darts live picker with the explicit World Championship caps of tracking/results_darts.md.

Same model, same fitted parameters and the same tier logic as darts_picks.py / darts_backtest.py (reports/darts_calib.json);
nothing is refitted. On top of darts_picks.tier_of() this applies the weak-spot rules from results_darts.md:
  * player 180s Unders (385/386): Tier 1 from model 0.80 (band + World Championship cell must pass)
  * player 180s Overs: only from 0.85 (home, 385) / 0.90 (away, 386); below that the leg is excluded
  * total 180s Under (384): 0.80-0.85 band may be Tier 1; model 0.85+ is capped at Tier 2 (only 31 WC cases)
  * total 180s Over (384): only from model 0.85
  * round 3+ (first to 4+ sets, best of 7+): every Under capped at Tier 2
  * failing events / cells are excluded (tier_of returns None for them; formats not wired are skipped)
  * ONE leg per match (the strongest: Tier 1 before Tier 2, then highest backtest win rate, then price)
  * ambiguous short player names and players with no history are skipped, never guessed
  * live rules: price >= 1.20 and model - SportyBet probability in 0..0.15

  python darts_live_picks.py [--to YYYY-MM-DD] [--debug]
      -> reports/extra_picks_darts_{today}.json  (today's and tomorrow's events by default)
Refresh data first:  python collect_darts_fs.py collect --group tv --from 2026
Books nothing.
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
import darts_picks as DP
from book_favs import LAGOS, http, sporty_all

HERE = Path(__file__).resolve().parent
OUT_KEYS = ["ko", "lg", "game", "market", "pick", "price", "book", "model", "est", "tier", "type", "sport",
            "eventId", "marketId", "specifier", "outcomeId"]


def wc_caps(mid: str, side: str, mp: float, T: int, tier):
    """Apply results_darts.md World Championship caps. Returns (tier or None, note)."""
    if tier is None:
        return None, ""
    if side == "Over":
        if mid == "385" and mp < 0.85:
            return None, "WC home Over only from 0.85"
        if mid == "386" and mp < 0.90:
            return None, "WC away Over only from 0.90"
        if mid == "384" and mp < 0.85:
            return None, "WC total Over only from 0.85"
    if side == "Under":
        if mid == "384" and mp >= 0.85:
            tier, note = 2, "WC total Under 0.85+: Tier 2 cap"
        else:
            note = ""
        if T >= 4:
            return 2, (note + "; " if note else "") + f"setsFT{T} (round 3+) Under: Tier 2 cap"
        return tier, note
    return tier, ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--to", default=str(dt.datetime.now(LAGOS).date() + dt.timedelta(days=1)))
    ap.add_argument("--debug", action="store_true")
    a = ap.parse_args()
    today = dt.datetime.now(LAGOS).date()

    D = DB_.load()
    D, state = DB_.pass1(D)
    elo, w180, wl = state["elo"], state["w180"], state["wlegs"]
    META = DP.META
    a_leg, coef, b, alpha = META["a_leg"], np.array(META["prior"]), np.array(META["glm"]), META["alpha"]
    co_rate = float(META["co170_rate"]["0.0"])

    con = sqlite3.connect(DB_.DB)
    ids = {}
    for (name,) in con.execute("SELECT home FROM darts_matches UNION SELECT away FROM darts_matches"):
        ids[DB_._key(name)] = name
    end = dt.datetime.combine(dt.date.fromisoformat(a.to), dt.time(23, 59), tzinfo=LAGOS).timestamp()
    now = time.time() + 10 * 60
    evs = [e for e in sporty_all(22, "1") if now <= e.get("estimateStartTime", 0) / 1000 <= end]
    full = defaultdict(set)
    for e in evs:
        for n in (e.get("homeTeamName", ""), e.get("awayTeamName", "")):
            full[DB_._key(n)].add(n)
    clash = {k for k, v in full.items() if len(v) > 1}
    print(f"{len(evs)} darts matches on SportyBet now..{a.to}"
          + (f"; ambiguous short names skipped: {sorted(clash)}" if clash else ""))

    cands, skipped = defaultdict(list), collections.Counter()
    for e in evs:
        tour = next((v for k, v in DP.TOURS.items() if k in e.get("_tour", "")), None)
        hn, an = e.get("homeTeamName", ""), e.get("awayTeamName", "")
        if not tour:
            skipped[f"event format not validated: {e.get('_tour')}"] += 1
            continue
        slug, set_T, by2 = tour
        h = None if DB_._key(hn) in clash else ids.get(DB_._key(hn))
        aw = None if DB_._key(an) in clash else ids.get(DB_._key(an))
        if not (h and aw) or w180.get(h) is None or w180.get(aw) is None:
            skipped["player ambiguous / not matched / no 180s history"] += 1
            print(f"  skip {hn} v {an}: matched {bool(h)}/{bool(aw)}")
            continue
        d = http(f"https://www.sportybet.com/api/ng/factsCenter/event?eventId={e['eventId']}&productId=3").get("data") or {}
        T = None
        for m in d.get("markets") or []:
            mm = re.search(r"bestof:(\d+)", m.get("specifier") or "")
            if str(m.get("id")) == "532" and mm:
                T = (int(mm.group(1)) + 1) // 2
        if not T:
            skipped["no sets format (market 532)"] += 1
            continue
        fmt = f"setsFT{T}"
        p = 1 / (1 + 10 ** (-a_leg * (elo.get(h, 1500) - elo.get(aw, 1500)) / 400))
        legs_pmf, _sets, _set1 = DB_.match_dist(round(p, 3), T, True, set_T, by2)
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
                side = ""
                if mid in DP.KEY and mt:
                    line = float(mt.group(1))
                    pmf = {"384": pt, "385": ph, "386": pa}[mid]
                    po = float(pmf[int(line + 0.5):].sum() / pmf.sum())
                    side = "Over" if desc.startswith("Over") else "Under"
                    mp, key = (po if side == "Over" else 1 - po), f"{DP.KEY[mid]} | {side}"
                elif mid == "1264" and desc == "No":
                    mp, key = float(sum(v * math.exp(-co_rate * k) for k, v in legs_pmf.items())), "1264 170 checkout | No"
                else:
                    continue
                if a.debug and mp >= 0.75:
                    print(f"    DBG {hn} v {an} | {m.get('desc')} {spec} {desc} @{price} model {mp:.3f} SB {sp:.3f}")
                if mp < 0.80:
                    continue
                if price < 1.20:
                    skipped["price below 1.20"] += 1
                    continue
                if not (0 <= mp - sp <= 0.15):
                    skipped["model > 15 pts above SportyBet" if mp > sp else "model below SportyBet"] += 1
                    continue
                tr, est, why = DP.tier_of(key, mp, slug, fmt)
                if slug == "world/pdc-world-championship" and side:
                    tr, note = wc_caps(mid, side, mp, T, tr)
                    why += (f"; {note}" if note else "")
                if not tr:
                    skipped[f"not validated / WC cap ({key})"] += 1
                    continue
                cands[e["eventId"]].append({
                    "ko": dt.datetime.fromtimestamp(e["estimateStartTime"] / 1000, LAGOS).strftime("%Y-%m-%d %H:%M"),
                    "lg": e["_tour"], "game": f"{hn} v {an}", "market": m.get("desc"), "pick": desc,
                    "price": price, "book": round(sp, 4), "model": round(mp, 4), "est": round(est, 4), "tier": tr,
                    "type": f"darts {key.replace('384 total 180s', 'total 180s').replace('385 home 180s', 'player 180s (home)').replace('386 away 180s', 'player 180s (away)')}",
                    "sport": "darts", "eventId": e["eventId"], "marketId": mid, "specifier": spec,
                    "outcomeId": str(o["id"]), "_why": why})
        time.sleep(0.3)

    legs = []
    for eid, rows in cands.items():
        rows.sort(key=lambda r: (r["tier"], -r["est"], -r["price"]))
        legs.append(rows[0])
        if len(rows) > 1:
            skipped["extra legs in same match dropped (one per match)"] += len(rows) - 1
    legs.sort(key=lambda r: (r["tier"], r["ko"], -r["est"]))
    print(f"{len(legs)} legs | Tier 1: {sum(r['tier'] == 1 for r in legs)} | Tier 2: {sum(r['tier'] == 2 for r in legs)}"
          f" | skipped: {dict(skipped)}\n")
    for r in legs:
        print(f"  T{r['tier']} {r['ko'][5:]} {r['game'][:36]:36} | {r['market'][:24]:24} {r['pick']:10} @{r['price']:.2f} | "
              f"model {r['model']:.0%} SB {r['book']:.0%} | backtest {r['est']:.1%} | {r['_why']}")
    out = [{k: r[k] for k in OUT_KEYS} for r in legs]
    path = HERE / "reports" / f"extra_picks_darts_{today}.json"
    path.write_text(json.dumps(out, indent=1))
    print(f"-> {path}")


if __name__ == "__main__":
    main()
