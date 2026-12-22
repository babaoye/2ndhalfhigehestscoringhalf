"""StatsInsider (levy-edge.statsinsider.com.au) multi-sport prediction collector & backtest.

Pulls pre-game 10,000-sim model probabilities (`PreData`), bookmaker odds (`aggregatedBettingInfo`),
and final/quarter scores (`LiveData`), caches raw round JSONs in `oddsportal_bt/cache_si/`,
and evaluates calibration (Brier score), win rate by probability band, and ROI at real prices
using the exact same older-vs-newer split used in the ESPN NBA backtest.

Usage:
  python oddsportal_bt/statsinsider_bt.py --sport NBA --seasons 2024 2025 2026
  python oddsportal_bt/statsinsider_bt.py --sport CBB --seasons 2025 2026
"""
from __future__ import annotations

import argparse
import json
import math
import time
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests

HERE = Path(__file__).resolve().parent
CACHE_DIR = HERE / "cache_si"
REPORTS_DIR = HERE / "reports"
BASE_URL = "https://levy-edge.statsinsider.com.au/round/matches"
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}


def fetch_round(sess: requests.Session, sport: str, season: int, rnd: int) -> List[Dict[str, Any]]:
    cf = CACHE_DIR / f"{sport}_{season}_{rnd}.json"
    if cf.exists():
        return json.loads(cf.read_text(encoding="utf-8"))
    url = f"{BASE_URL}?Sport={sport}&Round={rnd}&Season={season}&strip=true&best_bets=true"
    try:
        r = sess.get(url, headers=HEADERS, timeout=15)
        if r.status_code != 200:
            data: List[Dict[str, Any]] = []
        else:
            raw = r.json()
            data = raw if isinstance(raw, list) else []
    except Exception:
        data = []
    # Only cache empty rounds for past seasons; avoid locking future rounds permanently
    if data or season < 2026:
        cf.write_text(json.dumps(data), encoding="utf-8")
    time.sleep(0.15)
    return data


def _devig_two_way(h_odds: float, a_odds: float) -> Tuple[Optional[float], Optional[float]]:
    if not h_odds or not a_odds or h_odds <= 1.0 or a_odds <= 1.0:
        return None, None
    ih, ia = 1.0 / h_odds, 1.0 / a_odds
    s = ih + ia
    return ih / s, ia / s


def parse_games(rounds_data: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    games: List[Dict[str, Any]] = []
    seen = set()
    for m in rounds_data:
        md = m.get("MatchData") or {}
        pd = m.get("PreData") or {}
        ld = m.get("LiveData") or {}
        bi = m.get("aggregatedBettingInfo") or {}
        mid = md.get("SIMatchID")
        if not mid or mid in seen:
            continue
        is_done = bool(ld.get("alreadyOver")) or str(ld.get("status") or "").lower() in (
            "completed", "closed", "final", "ft", "complete"
        )
        if not is_done:
            continue
        hs = ld.get("homeScore")
        as_ = ld.get("awayScore")
        if hs is None or as_ is None or hs == as_:
            continue
        ph = pd.get("PythagHome")
        pa = pd.get("PythagAway")
        if ph is None or pa is None or not (0 < ph < 1):
            continue
        ho = bi.get("HomeOdds")
        ao = bi.get("AwayOdds")
        mh, ma = _devig_two_way(float(ho or 0), float(ao or 0))
        if mh is None or ma is None:
            continue
        pred_total = pd.get("PredTotal")
        if pred_total is None and pd.get("PredHomeScore") is not None and pd.get("PredAwayScore") is not None:
            pred_total = float(pd["PredHomeScore"]) + float(pd["PredAwayScore"])
        seen.add(mid)
        games.append(
            {
                "id": mid,
                "season": md.get("Season"),
                "round": md.get("RoundNumber"),
                "date": md.get("Date") or "",
                "ts": md.get("DateStamp") or 0,
                "home": (md.get("HomeTeam") or {}).get("Abv", ""),
                "away": (md.get("AwayTeam") or {}).get("Abv", ""),
                "hs": int(hs),
                "as": int(as_),
                "home_won": 1 if hs > as_ else 0,
                "si_ph": float(ph),
                "si_pa": float(pa),
                "mkt_ph": float(mh),
                "mkt_pa": float(ma),
                "ho": float(ho),
                "ao": float(ao),
                "pred_margin": pd.get("PredMargin"),
                "pred_total": pred_total,
                "home_line": bi.get("HomeLine"),
                "home_line_odds": bi.get("HomeLineOdds"),
                "total_line": bi.get("TotalLine"),
                "over_odds": bi.get("OverOdds"),
                "under_odds": bi.get("UnderOdds"),
                "last_updated": pd.get("LastUpdated") or "",
                "q_home": [ld.get(f"homeQ{i}") for i in (1, 2, 3, 4)],
                "q_away": [ld.get(f"awayQ{i}") for i in (1, 2, 3, 4)],
            }
        )
    games.sort(key=lambda g: g["ts"])
    return games


def brier(games: List[Dict[str, Any]], key: str) -> float:
    return sum((g[key] - g["home_won"]) ** 2 for g in games) / max(len(games), 1)


def summarize(sport: str, games: List[Dict[str, Any]], split_date: str = "2025-07-01") -> str:
    lines: List[str] = []
    lines.append(f"=== StatsInsider {sport} Backtest ({len(games)} finished games with pre-game probs + odds) ===")
    if not games:
        return "\n".join(lines)

    old = [g for g in games if g["date"] < split_date]
    new = [g for g in games if g["date"] >= split_date]
    lines.append(f"Split: OLDER (<{split_date}): {len(old)} games | NEWER (>={split_date}): {len(new)} games")
    lines.append(f"Brier score (lower=better):  ALL   SI={brier(games, 'si_ph'):.4f}  vs  Market={brier(games, 'mkt_ph'):.4f}")
    if old:
        lines.append(f"                             OLDER SI={brier(old, 'si_ph'):.4f}  vs  Market={brier(old, 'mkt_ph'):.4f}")
    if new:
        lines.append(f"                             NEWER SI={brier(new, 'si_ph'):.4f}  vs  Market={brier(new, 'mkt_ph'):.4f}")

    # Calibration by SI favourite probability band
    lines.append("\n-- SI Favourite Chance (ALL / OLDER / NEWER) & Flat ROI at real odds --")
    bands = [(0.50, 0.60), (0.60, 0.70), (0.70, 0.80), (0.80, 0.85), (0.85, 0.90), (0.90, 0.95), (0.95, 1.01)]
    for lo, hi in bands:
        def _stat(sub):
            picks = []
            for g in sub:
                if g["si_ph"] >= g["si_pa"]:
                    p, mp, o, w = g["si_ph"], g["mkt_ph"], g["ho"], g["home_won"]
                else:
                    p, mp, o, w = g["si_pa"], g["mkt_pa"], g["ao"], 1 - g["home_won"]
                if lo <= p < hi:
                    picks.append((w, o, mp))
            if not picks:
                return "   -   "
            n = len(picks)
            wr = sum(w for w, _, _ in picks) / n
            roi = (sum((o - 1) if w else -1 for w, o, _ in picks)) / n
            return f"{wr:5.1%} (n={n:4}, ROI {roi:+5.1%})"

        lines.append(f"  {int(lo*100):2}-{int(min(hi,1.0)*100):3}%:  ALL {_stat(games)} | OLD {_stat(old)} | NEW {_stat(new)}")

    # Where SI rates a favourite HIGHER than the market (potential edge)
    lines.append("\n-- SI rates favourite >= X% AND ABOVE market (fair edge > min_edge) --")
    for min_p in (0.70, 0.80, 0.85, 0.90):
        for min_edge in (0.0, 0.03, 0.05):
            def _edge_stat(sub):
                picks = []
                for g in sub:
                    if g["si_ph"] >= g["si_pa"]:
                        p, mp, o, w = g["si_ph"], g["mkt_ph"], g["ho"], g["home_won"]
                    else:
                        p, mp, o, w = g["si_pa"], g["mkt_pa"], g["ao"], 1 - g["home_won"]
                    if p >= min_p and (p - mp) >= min_edge:
                        picks.append((w, o, mp))
                if not picks:
                    return "   -   "
                n = len(picks)
                wr = sum(w for w, _, _ in picks) / n
                mwr = sum(mp for _, _, mp in picks) / n
                roi = (sum((o - 1) if w else -1 for w, o, _ in picks)) / n
                return f"won {wr:5.1%} vs mkt {mwr:5.1%} ROI {roi:+5.1%} (n={n})"

            lines.append(f"  SI>={int(min_p*100)}% +{int(min_edge*100)}% edge: ALL {_edge_stat(games)} | NEW {_edge_stat(new)}")

    # Spread & Total model-vs-line checks
    lines.append("\n-- Spread (HomeLine) & Total (TotalLine) when SI disagrees with book --")
    for thresh in (1.5, 3.0, 5.0):
        sp_picks = []
        tot_picks = []
        for g in games:
            hl = g.get("home_line")
            pm = g.get("pred_margin")
            hlo = g.get("home_line_odds") or 1.91
            if hl is not None and pm is not None:
                # book implied home margin is -hl (e.g. HomeLine=-4.5 -> home favored by 4.5)
                edge = float(pm) - (-float(hl))
                if abs(edge) >= thresh:
                    actual_margin = g["hs"] - g["as"]
                    home_cover = actual_margin + float(hl)
                    if home_cover == 0:
                        continue
                    won = (home_cover > 0) if edge > 0 else (home_cover < 0)
                    sp_picks.append((1 if won else 0, float(hlo)))
            tl = g.get("total_line")
            pt = g.get("pred_total")
            if tl is not None and pt is not None:
                diff = float(pt) - float(tl)
                if abs(diff) >= thresh:
                    actual_tot = g["hs"] + g["as"]
                    if actual_tot == float(tl):
                        continue
                    won = (actual_tot > float(tl)) if diff > 0 else (actual_tot < float(tl))
                    odd = float(g.get("over_odds") if diff > 0 else g.get("under_odds") or 1.91)
                    tot_picks.append((1 if won else 0, odd))
        sp_s = f"{sum(w for w,_ in sp_picks)/len(sp_picks):5.1%} ROI {sum((o-1) if w else -1 for w,o in sp_picks)/len(sp_picks):+5.1%} (n={len(sp_picks)})" if sp_picks else "-"
        to_s = f"{sum(w for w,_ in tot_picks)/len(tot_picks):5.1%} ROI {sum((o-1) if w else -1 for w,o in tot_picks)/len(tot_picks):+5.1%} (n={len(tot_picks)})" if tot_picks else "-"
        lines.append(f"  |edge| >= {thresh:3.1f} pts:  Spread {sp_s}  |  Total {to_s}")

    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sport", default="NBA")
    ap.add_argument("--seasons", nargs="+", type=int, default=[2024, 2025, 2026])
    ap.add_argument("--max-round", type=int, default=200)
    ap.add_argument("--split", default="2025-07-01")
    args = ap.parse_args()

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    sess = requests.Session()

    all_raw: List[Dict[str, Any]] = []
    for s in args.seasons:
        empty_streak = 0
        s_count = 0
        for rnd in range(1, args.max_round + 1):
            data = fetch_round(sess, args.sport, s, rnd)
            if not data:
                empty_streak += 1
                if empty_streak >= 10:
                    break
                continue
            empty_streak = 0
            all_raw.extend(data)
            s_count += len(data)
        print(f"Loaded {args.sport} season {s}: {s_count} raw match rows", flush=True)

    games = parse_games(all_raw)
    report = summarize(args.sport, games, split_date=args.split)
    print("\n" + report, flush=True)
    out_path = REPORTS_DIR / f"statsinsider_{args.sport.lower()}_bt.txt"
    out_path.write_text(report, encoding="utf-8")
    print(f"\nSaved report -> {out_path}", flush=True)


if __name__ == "__main__":
    main()
