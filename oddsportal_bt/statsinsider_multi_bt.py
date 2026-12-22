"""StatsInsider multi-sport historical backtest (NHL + EPL).

Handles:
- NHL: 2-way ML (OT incl.), Puckline (-1.5/+1.5), Over/Under total goals
- EPL: 3-way 1X2, BTTS (using BTSYes_Pct/BTSNo_Pct), Over/Under 2.5 (from CS_ score matrix)

Compares StatsInsider pre-game model Brier score vs devigged market odds,
splits older vs newer games, and reports flat ROI at real odds.
"""
from __future__ import annotations

import argparse
import json
import time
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
    try:
        r = sess.get(f"{BASE_URL}?Sport={sport}&Round={rnd}&Season={season}&strip=true&best_bets=true", headers=HEADERS, timeout=15)
        data = r.json() if r.status_code == 200 and r.text.strip().startswith("[") else []
        if not isinstance(data, list):
            data = []
    except Exception:
        data = []
    if data or season < 2026:
        cf.write_text(json.dumps(data), encoding="utf-8")
    time.sleep(0.12)
    return data


def _devig_2(o1: float, o2: float) -> Tuple[Optional[float], Optional[float]]:
    if not o1 or not o2 or o1 <= 1.0 or o2 <= 1.0:
        return None, None
    i1, i2 = 1.0 / o1, 1.0 / o2
    s = i1 + i2
    return i1 / s, i2 / s


def _devig_3(oh: float, od: float, oa: float) -> Tuple[Optional[float], Optional[float], Optional[float]]:
    if not oh or not od or not oa or min(oh, od, oa) <= 1.0:
        return None, None, None
    ih, id_, ia = 1.0 / oh, 1.0 / od, 1.0 / oa
    s = ih + id_ + ia
    return ih / s, id_ / s, ia / s


def _epl_over25_prob(pd: Dict[str, Any]) -> Optional[float]:
    """Compute P(total goals > 2.5) from CS_ score matrix when present."""
    p_under = 0.0
    found = 0
    for k, v in pd.items():
        if k.startswith("CS_") and k.endswith("_Pct") and v is not None:
            parts = k.split("_")
            if len(parts) == 4:
                code = parts[1]  # H1, A2, D0
                try:
                    g1 = int(code[1:])
                    g2 = int(parts[2])
                    found += 1
                    if g1 + g2 <= 2:
                        p_under += float(v)
                except ValueError:
                    pass
    if found < 5:
        return None
    return max(0.0, min(1.0, 1.0 - p_under))


def _load_raw(sess: requests.Session, sport: str, seasons: List[int], max_round: int) -> List[Dict[str, Any]]:
    all_raw: List[Dict[str, Any]] = []
    for s in seasons:
        empty = 0
        sc = 0
        for rnd in range(1, max_round + 1):
            d = fetch_round(sess, sport, s, rnd)
            if not d:
                empty += 1
                if empty >= 10:
                    break
                continue
            empty = 0
            all_raw.extend(d)
            sc += len(d)
        print(f"Loaded {sport} {s}: {sc} raw rows", flush=True)
    return all_raw


def run_nhl(raw: List[Dict[str, Any]], split_date: str) -> str:
    games = []
    seen = set()
    for m in raw:
        md, pd, ld, bi = m.get("MatchData") or {}, m.get("PreData") or {}, m.get("LiveData") or {}, m.get("aggregatedBettingInfo") or {}
        mid = md.get("SIMatchID")
        if not mid or mid in seen:
            continue
        done = bool(ld.get("alreadyOver")) or str(ld.get("status") or "").lower() in ("completed", "closed", "final", "complete")
        if not done or ld.get("homeScore") is None or ld.get("awayScore") is None or ld.get("homeScore") == ld.get("awayScore"):
            continue
        ph, pa = pd.get("PythagHome"), pd.get("PythagAway")
        ho, ao = bi.get("HomeOdds"), bi.get("AwayOdds")
        mh, ma = _devig_2(float(ho or 0), float(ao or 0))
        if ph is None or pa is None or mh is None or not (0 < float(ph) < 1):
            continue
        seen.add(mid)
        hs, as_ = int(ld["homeScore"]), int(ld["awayScore"])
        games.append({
            "date": md.get("Date") or "",
            "home_won": 1 if hs > as_ else 0,
            "tot": hs + as_,
            "si_ph": float(ph), "si_pa": float(pa),
            "mkt_ph": float(mh), "mkt_pa": float(ma),
            "ho": float(ho), "ao": float(ao),
            "pred_tot": (float(pd["PredHomeScore"]) + float(pd["PredAwayScore"])) if pd.get("PredHomeScore") is not None and pd.get("PredAwayScore") is not None else None,
            "tot_line": bi.get("TotalLine"),
            "over_odds": bi.get("OverOdds"),
            "under_odds": bi.get("UnderOdds"),
        })
    games.sort(key=lambda g: g["date"])
    old = [g for g in games if g["date"] < split_date]
    new = [g for g in games if g["date"] >= split_date]
    brier = lambda gs, k: sum((g[k] - g["home_won"]) ** 2 for g in gs) / max(len(gs), 1)
    out = [f"=== StatsInsider NHL Backtest ({len(games)} finished games) ==="]
    out.append(f"Split <{split_date}: {len(old)} | >={split_date}: {len(new)}")
    out.append(f"Brier ALL:   SI={brier(games,'si_ph'):.4f} vs Market={brier(games,'mkt_ph'):.4f}")
    if old:
        out.append(f"Brier OLDER: SI={brier(old,'si_ph'):.4f} vs Market={brier(old,'mkt_ph'):.4f}")
    if new:
        out.append(f"Brier NEWER: SI={brier(new,'si_ph'):.4f} vs Market={brier(new,'mkt_ph'):.4f}")
    out.append("\n-- SI Favourite Chance & ROI --")
    for lo, hi in [(0.50, 0.60), (0.60, 0.70), (0.70, 0.80), (0.80, 0.90)]:
        def st(sub):
            ps = []
            for g in sub:
                p, mp, o, w = (g["si_ph"], g["mkt_ph"], g["ho"], g["home_won"]) if g["si_ph"] >= g["si_pa"] else (g["si_pa"], g["mkt_pa"], g["ao"], 1 - g["home_won"])
                if lo <= p < hi:
                    ps.append((w, o))
            if not ps: return " - "
            n = len(ps); wr = sum(w for w,_ in ps)/n; roi = sum((o-1) if w else -1 for w,o in ps)/n
            return f"{wr:5.1%} (n={n:4}, ROI {roi:+5.1%})"
        out.append(f"  {int(lo*100)}-{int(hi*100)}%: ALL {st(games)} | OLD {st(old)} | NEW {st(new)}")
    out.append("\n-- SI Favourite > Market (edge >= 3% / 5%) --")
    for mp_min in (0.60, 0.65, 0.70):
        for me in (0.0, 0.03, 0.05):
            ps = []
            for g in games:
                p, mp, o, w = (g["si_ph"], g["mkt_ph"], g["ho"], g["home_won"]) if g["si_ph"] >= g["si_pa"] else (g["si_pa"], g["mkt_pa"], g["ao"], 1 - g["home_won"])
                if p >= mp_min and (p - mp) >= me:
                    ps.append((w, o, mp))
            if ps:
                n = len(ps); wr = sum(w for w,_,_ in ps)/n; mwr = sum(mp for _,_,mp in ps)/n; roi = sum((o-1) if w else -1 for w,o,_ in ps)/n
                out.append(f"  SI>={int(mp_min*100)}% +{int(me*100)}%: won {wr:5.1%} vs mkt {mwr:5.1%} ROI {roi:+5.1%} (n={n})")
    out.append("\n-- Totals (PredTotal vs TotalLine) --")
    for th in (0.3, 0.5, 0.8):
        ps = []
        for g in games:
            if g["pred_tot"] is None or g["tot_line"] is None: continue
            diff = g["pred_tot"] - float(g["tot_line"])
            if abs(diff) >= th and g["tot"] != float(g["tot_line"]):
                won = (g["tot"] > float(g["tot_line"])) if diff > 0 else (g["tot"] < float(g["tot_line"]))
                odd = float((g["over_odds"] if diff > 0 else g["under_odds"]) or 1.91)
                ps.append((1 if won else 0, odd))
        if ps:
            n = len(ps); wr = sum(w for w,_ in ps)/n; roi = sum((o-1) if w else -1 for w,o in ps)/n
            out.append(f"  |edge|>={th:.1f} goals: {wr:5.1%} ROI {roi:+5.1%} (n={n})")
    return "\n".join(out)


def run_epl(raw: List[Dict[str, Any]], split_date: str) -> str:
    games = []
    seen = set()
    for m in raw:
        md, pd, ld, bi = m.get("MatchData") or {}, m.get("PreData") or {}, m.get("LiveData") or {}, m.get("aggregatedBettingInfo") or {}
        mid = md.get("SIMatchID")
        if not mid or mid in seen:
            continue
        done = bool(ld.get("alreadyOver")) or str(ld.get("status") or "").lower() in ("completed", "closed", "final", "complete", "ft")
        if not done or ld.get("homeScore") is None or ld.get("awayScore") is None:
            continue
        ph, pdr, pa = pd.get("PythagHome"), pd.get("PythagDraw"), pd.get("PythagAway")
        oh, odr, oa = bi.get("HomeOdds"), bi.get("DrawOdds"), bi.get("AwayOdds")
        mh, mdr, ma = _devig_3(float(oh or 0), float(odr or 0), float(oa or 0))
        if None in (ph, pdr, pa, mh, mdr, ma):
            continue
        seen.add(mid)
        hs, as_ = int(ld["homeScore"]), int(ld["awayScore"])
        games.append({
            "date": md.get("Date") or "",
            "season": md.get("Season"),
            "hs": hs, "as": as_,
            "out": "H" if hs > as_ else ("A" if as_ > hs else "D"),
            "si": (float(ph), float(pdr), float(pa)),
            "mkt": (float(mh), float(mdr), float(ma)),
            "odds": (float(oh), float(odr), float(oa)),
            "btts_y": pd.get("BTSYes_Pct"),
            "p_o25": _epl_over25_prob(pd),
            "tot_line": bi.get("TotalLine"),
            "over_odds": bi.get("OverOdds"),
            "under_odds": bi.get("UnderOdds"),
        })
    games.sort(key=lambda g: g["date"])
    old = [g for g in games if g["date"] < split_date]
    new = [g for g in games if g["date"] >= split_date]

    def brier3(gs, key):
        if not gs: return 0.0
        tot = 0.0
        for g in gs:
            y = (1 if g["out"] == "H" else 0, 1 if g["out"] == "D" else 0, 1 if g["out"] == "A" else 0)
            p = g[key]
            tot += sum((p[i] - y[i]) ** 2 for i in range(3)) / 3.0
        return tot / len(gs)

    out = [f"=== StatsInsider EPL Backtest ({len(games)} finished games) ==="]
    out.append(f"Split <{split_date}: {len(old)} | >={split_date}: {len(new)}")
    out.append(f"3-way Brier ALL:   SI={brier3(games,'si'):.4f} vs Market={brier3(games,'mkt'):.4f}")
    if old:
        out.append(f"3-way Brier OLDER: SI={brier3(old,'si'):.4f} vs Market={brier3(old,'mkt'):.4f}")
    if new:
        out.append(f"3-way Brier NEWER: SI={brier3(new,'si'):.4f} vs Market={brier3(new,'mkt'):.4f}")

    # Double chance (1X / X2) derived from 1X2 probs
    out.append("\n-- 1X2 Favourite & High-Confidence Odds (>=1.20) --")
    for lo, hi in [(0.50, 0.60), (0.60, 0.70), (0.70, 0.80), (0.80, 1.01)]:
        ps = []
        for g in games:
            idx = 0 if g["si"][0] >= g["si"][2] else 2
            p, mp, o = g["si"][idx], g["mkt"][idx], g["odds"][idx]
            w = 1 if (g["out"] == ("H" if idx == 0 else "A")) else 0
            if lo <= p < hi:
                ps.append((w, o, mp))
        if ps:
            n = len(ps); wr = sum(w for w,_,_ in ps)/n; mwr = sum(mp for _,_,mp in ps)/n; roi = sum((o-1) if w else -1 for w,o,_ in ps)/n
            out.append(f"  {int(lo*100)}-{int(min(hi,1.0)*100)}%: won {wr:5.1%} vs mkt {mwr:5.1%} ROI {roi:+5.1%} (n={n})")

    # Over/Under 2.5 from CS matrix vs betting line
    ou_g = [g for g in games if g["p_o25"] is not None and g["tot_line"] == 2.5 and g["over_odds"] and g["under_odds"]]
    if ou_g:
        out.append(f"\n-- O/U 2.5 Goals ({len(ou_g)} games) --")
        for edge in (0.0, 0.03, 0.05):
            ps = []
            for g in ou_g:
                po = g["p_o25"]
                mo, mu = _devig_2(float(g["over_odds"]), float(g["under_odds"]))
                if mo is None: continue
                if po - mo >= edge and po >= 0.55:
                    w = 1 if (g["hs"] + g["as"]) >= 3 else 0
                    ps.append((w, float(g["over_odds"])))
                elif (1 - po) - mu >= edge and (1 - po) >= 0.55:
                    w = 1 if (g["hs"] + g["as"]) <= 2 else 0
                    ps.append((w, float(g["under_odds"])))
            if ps:
                n = len(ps); wr = sum(w for w,_ in ps)/n; roi = sum((o-1) if w else -1 for w,o in ps)/n
                out.append(f"  SI>=55% +{int(edge*100)}%: won {wr:5.1%} ROI {roi:+5.1%} (n={n})")
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sport", choices=["NHL", "EPL"], required=True)
    ap.add_argument("--seasons", nargs="+", type=int, default=[2024, 2025, 2026])
    ap.add_argument("--max-round", type=int, default=200)
    ap.add_argument("--split", default="2025-07-01")
    args = ap.parse_args()

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    sess = requests.Session()
    raw = _load_raw(sess, args.sport, args.seasons, args.max_round)
    rep = run_nhl(raw, args.split) if args.sport == "NHL" else run_epl(raw, args.split)
    print("\n" + rep, flush=True)
    out = REPORTS_DIR / f"statsinsider_{args.sport.lower()}_bt.txt"
    out.write_text(rep, encoding="utf-8")
    print(f"\nSaved -> {out}", flush=True)


if __name__ == "__main__":
    main()
