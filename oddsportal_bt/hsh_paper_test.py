"""25-game Highest Scoring Half (2nd Half, mkt 52) paper test & grader (2026-11-28 .. 2026-12-06)."""
import argparse
import csv
import datetime as dt
import json
import math
import ssl
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import certifi

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

from book_favs import LAGOS, SH, apif_fixtures, apif_keys, sim

CTX = ssl.create_default_context(cafile=certifi.where())

CSV_PATH = ROOT / "tracking" / "hsh_paper_test_2026-11-28_12-06.csv"
JSON_PATH = HERE / "reports" / "hsh_paper_test_2026-11-28_12-06.json"

CSV_FIELDS = [
    "id",
    "tier",
    "kickoff_lagos",
    "league",
    "game",
    "pick",
    "sb_2h_odds",
    "o25_prob",
    "fav_prob",
    "draw_prob",
    "eventId",
    "marketId",
    "outcomeId",
    "ref_code",
    "ht_score",
    "ft_score",
    "g1",
    "g2",
    "result",
    "pnl_1u",
]

FIXTURES = [
    # Tier A_STRICT: O2.5 >= 70% + Fav 65-85% + SB 2H >= 2.10
    ("A_STRICT", "sr:match:72478740", "Spain - LaLiga", "Real Madrid v Alaves"),
    ("A_STRICT", "sr:match:71945436", "Italy - Serie A", "Roma v Monza"),
    # Tier B_FACUP: England - FA Cup + SB 2H >= 2.10
    ("B_FACUP", "sr:match:76511440", "England - FA Cup", "Wimborne Town v Bradford City FC"),
    ("B_FACUP", "sr:match:76511446", "England - FA Cup", "Wycombe Wanderers v Milton Keynes Dons"),
    ("B_FACUP", "sr:match:76511408", "England - FA Cup", "Chesterfield FC v Cheltenham Town"),
    ("B_FACUP", "sr:match:76511426", "England - FA Cup", "Colchester United v Mansfield Town"),
    ("B_FACUP", "sr:match:76511414", "England - FA Cup", "Exeter City v Stevenage FC"),
    ("B_FACUP", "sr:match:76511434", "England - FA Cup", "Grimsby Town v Oldham Athletic"),
    ("B_FACUP", "sr:match:76511444", "England - FA Cup", "Reading FC v Stockport County FC"),
    ("B_FACUP", "sr:match:76511428", "England - FA Cup", "Rochdale AFC v Newport County"),
    ("B_FACUP", "sr:match:76511436", "England - FA Cup", "Shrewsbury Town v Burton Albion"),
    # Tier C_STRICT_205: O2.5 >= 70% + Fav 65-85% at SB 2H ~2.05
    ("C_STRICT_205", "sr:match:72041280", "Netherlands - Eredivisie", "PSV Eindhoven v Go Ahead Eagles"),
    ("C_STRICT_205", "sr:match:72478730", "Spain - LaLiga", "RC Deportivo de A Coruna v Barcelona"),
    ("C_STRICT_205", "sr:match:72201750", "Scotland - Premiership", "Rangers v Dundee United"),
    ("C_STRICT_205", "sr:match:66887218", "Brazil - Brasileiro Serie A", "CR Flamengo RJ v Chapecoense SC"),
    ("C_STRICT_205", "sr:match:72723370", "Turkiye - Super Lig", "Galatasaray Istanbul v Caykur Rizespor"),
    ("C_STRICT_205", "sr:match:72513350", "Germany - Bundesliga", "Bayer Leverkusen v Borussia M'gladbach"),
    ("C_STRICT_205", "sr:match:72041300", "Netherlands - Eredivisie", "Willem II Tilburg v Feyenoord"),
    # Tier D_HIGH_PRICE: O2.5 63-68% + Fav 65-85% + Draw <= 17% + SB 2H >= 2.10
    ("D_HIGH_PRICE", "sr:match:71945432", "Italy - Serie A", "Inter v Genoa"),
    ("D_HIGH_PRICE", "sr:match:72036324", "France - Ligue 1", "PSG v Lorient"),
    ("D_HIGH_PRICE", "sr:match:72531032", "Portugal - Liga Portugal", "Benfica v FC Famalicao"),
    ("D_HIGH_PRICE", "sr:match:74748304", "Italy - Coppa Italia", "Inter v Genoa"),
    ("D_HIGH_PRICE", "sr:match:72201742", "Scotland - Premiership", "Dundee FC v Celtic"),
    ("D_HIGH_PRICE", "sr:match:74317746", "Italy - Coppa Italia", "Como 1907 v US Cremonese"),
    ("D_HIGH_PRICE", "sr:match:72340114", "England - Championship", "Middlesbrough FC v Derby County"),
]


def http_json(url: str, payload=None):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=SH)
    with urllib.request.urlopen(req, context=CTX, timeout=25) as r:
        return json.loads(r.read().decode("utf-8"))


def verify_one(idx: int, spec: tuple[str, str, str, str]) -> tuple[bool, dict]:
    tier, eid, league, expected_game = spec
    try:
        resp = http_json(f"https://www.sportybet.com/api/ng/factsCenter/event?eventId={eid}&productId=3")
    except Exception as exc:
        return False, {"id": idx, "tier": tier, "eid": eid, "game": expected_game, "reason": f"HTTP {exc}"}

    if resp.get("bizCode") != 10000 or not resp.get("data"):
        return False, {
            "id": idx,
            "tier": tier,
            "eid": eid,
            "game": expected_game,
            "reason": f"bizCode={resp.get('bizCode')} msg={resp.get('message')}",
        }

    ev = resp["data"]
    est_ms = ev.get("estimateStartTime", 0)
    now_ms = time.time() * 1000
    if est_ms <= now_ms + 600_000:
        return False, {
            "id": idx,
            "tier": tier,
            "eid": eid,
            "game": expected_game,
            "reason": f"Kickoff too close or started (est={est_ms})",
        }

    mkts = ev.get("markets") or []
    m1 = next((m for m in mkts if str(m.get("id")) == "1"), None)
    m18 = next((m for m in mkts if str(m.get("id")) == "18" and (m.get("specifier") or "") == "total=2.5"), None)
    m52 = next((m for m in mkts if str(m.get("id")) == "52"), None)

    if not m52 or m52.get("status") not in (0, None):
        return False, {
            "id": idx,
            "tier": tier,
            "eid": eid,
            "game": expected_game,
            "reason": f"mkt 52 missing or status={m52.get('status') if m52 else None}",
        }

    oc2h = next(
        (
            o
            for o in (m52.get("outcomes") or [])
            if "2nd" in (o.get("desc") or "").lower() and o.get("isActive", 1) != 0 and o.get("odds")
        ),
        None,
    )
    if not oc2h:
        return False, {
            "id": idx,
            "tier": tier,
            "eid": eid,
            "game": expected_game,
            "reason": "mkt 52 2nd half outcome missing/inactive",
        }

    fav_p = draw_p = 0.0
    if m1:
        ocs1 = {
            str(o.get("id")): float(o["odds"])
            for o in (m1.get("outcomes") or [])
            if o.get("odds") and float(o["odds"]) > 1.0
        }
        if all(k in ocs1 for k in ("1", "2", "3")):
            ih, id_, ia = 1.0 / ocs1["1"], 1.0 / ocs1["2"], 1.0 / ocs1["3"]
            s1 = ih + id_ + ia
            fav_p = max(ih / s1, ia / s1)
            draw_p = id_ / s1

    o25_p = 0.0
    if m18:
        ocs18 = {
            str(o.get("id")): float(o["odds"])
            for o in (m18.get("outcomes") or [])
            if o.get("odds") and float(o["odds"]) > 1.0
        }
        if "12" in ocs18 and "13" in ocs18:
            io, iu = 1.0 / ocs18["12"], 1.0 / ocs18["13"]
            o25_p = io / (io + iu)

    ko = dt.datetime.fromtimestamp(est_ms / 1000, LAGOS).strftime("%Y-%m-%d %H:%M")
    game_live = f"{ev.get('homeTeamName')} v {ev.get('awayTeamName')}"
    return True, {
        "id": idx,
        "tier": tier,
        "ko": ko,
        "league": league,
        "game": game_live,
        "pick": "2nd half",
        "odds": float(oc2h["odds"]),
        "o25_prob": round(o25_p, 4),
        "fav_prob": round(fav_p, 4),
        "draw_prob": round(draw_p, 4),
        "sel": {
            "eventId": eid,
            "marketId": "52",
            "specifier": "",
            "outcomeId": str(oc2h["id"]),
            "sportId": "sr:sport:1",
        },
    }


def run_init():
    with ThreadPoolExecutor(6) as ex:
        results = list(ex.map(lambda p: verify_one(p[0], p[1]), enumerate(FIXTURES, 1)))

    verified = []
    failures = []
    for ok, info in results:
        if ok:
            verified.append(info)
            print(
                f"PASS #{info['id']:02d} [{info['tier']:12s}] | {info['ko']} | {info['league']:25s} | "
                f"{info['game']:42s} | O2.5={info['o25_prob']:.1%} Fav={info['fav_prob']:.1%} "
                f"Draw={info['draw_prob']:.1%} | 2H={info['odds']:.2f}"
            )
        else:
            failures.append(info)
            print(f"FAIL #{info['id']:02d} [{info['tier']:12s}] | {info['game']} -> {info['reason']}")

    print(f"\nVerified {len(verified)}/{len(FIXTURES)} fixtures ({len(failures)} failed).")
    if len(failures) >= 2 or not verified:
        print(f"ABORTED: {len(failures)} failures -> {failures}")
        sys.exit(2)

    # Create ONE reference SportyBet share code for the 25 paper-test legs
    sels = [r["sel"] for r in verified]
    share_resp = http_json("https://www.sportybet.com/api/ng/orders/share", payload={"selections": sels})
    if share_resp.get("bizCode") != 10000:
        raise RuntimeError(f"Share creation failed: {share_resp}")
    ref_code = (share_resp.get("data") or {}).get("shareCode")
    if not ref_code:
        raise RuntimeError(f"Empty shareCode: {share_resp}")

    ver_resp = http_json(f"https://www.sportybet.com/api/ng/orders/share/{ref_code}")
    if ver_resp.get("bizCode") != 10000:
        raise RuntimeError(f"Share verification failed: {ver_resp}")
    vdata = ver_resp.get("data") or {}
    outcomes = vdata.get("outcomes") or vdata.get("selections") or []
    ok_share = len(outcomes) == len(verified)
    print(f"Reference Paper-Test Share Code: CODE={ref_code} | resolved={len(outcomes)}/{len(verified)} | Verify={ok_share}")
    if not ok_share:
        raise RuntimeError(f"Share verification count mismatch: {len(outcomes)} != {len(verified)}")

    CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(CSV_PATH, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        w.writeheader()
        for r in verified:
            w.writerow({
                "id": r["id"],
                "tier": r["tier"],
                "kickoff_lagos": r["ko"],
                "league": r["league"],
                "game": r["game"],
                "pick": r["pick"],
                "sb_2h_odds": f"{r['odds']:.2f}",
                "o25_prob": f"{r['o25_prob']:.3f}",
                "fav_prob": f"{r['fav_prob']:.3f}",
                "draw_prob": f"{r['draw_prob']:.3f}",
                "eventId": r["sel"]["eventId"],
                "marketId": r["sel"]["marketId"],
                "outcomeId": r["sel"]["outcomeId"],
                "ref_code": ref_code,
                "ht_score": "",
                "ft_score": "",
                "g1": "",
                "g2": "",
                "result": "PENDING",
                "pnl_1u": "",
            })

    payload = {
        "note": "PAPER TEST ONLY (1u virtual flat stake per single = 25u total). Not logged in tracking/picks_log.csv.",
        "created_lagos": dt.datetime.now(LAGOS).strftime("%Y-%m-%d %H:%M"),
        "ref_code": ref_code,
        "shareURL": vdata.get("shareURL"),
        "count": len(verified),
        "total_acca_odds": round(math.prod(r["odds"] for r in verified), 2),
        "legs": verified,
    }
    JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    JSON_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"Saved CSV:  {CSV_PATH}")
    print(f"Saved JSON: {JSON_PATH}")


def _parse_pair(s: str):
    if not s or ":" not in s:
        return None
    try:
        a, b = s.strip().split(":", 1)
        return int(a), int(b)
    except Exception:
        return None


def run_grade():
    if not CSV_PATH.exists():
        raise FileNotFoundError(f"Missing paper test CSV: {CSV_PATH}")
    with open(CSV_PATH, "r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))

    apif_cache = {}
    keys = apif_keys()
    now_lagos = dt.datetime.now(LAGOS)

    for r in rows:
        if r.get("result") in ("WON", "LOST"):
            continue
        ko_dt = dt.datetime.strptime(r["kickoff_lagos"], "%Y-%m-%d %H:%M").replace(tzinfo=LAGOS)
        if ko_dt + dt.timedelta(minutes=115) > now_lagos:
            r["result"] = "PENDING"
            continue

        ht = ft = None
        try:
            ev = http_json(f"https://www.sportybet.com/api/ng/factsCenter/event?eventId={r['eventId']}&productId=3").get("data") or {}
            ms = str(ev.get("matchStatus") or "").lower()
            gs = ev.get("gameScore") or []
            ss = ev.get("setScore") or ""
            if ms in ("ended", "ft", "aet", "ap", "closed", "3") or ss:
                p_ft = _parse_pair(ss)
                p_ht = _parse_pair(gs[0]) if gs else None
                if p_ft and p_ht:
                    ht, ft = p_ht, p_ft
        except Exception:
            pass

        if ht is None and keys:
            day = r["kickoff_lagos"][:10]
            if day not in apif_cache:
                apif_cache[day] = apif_fixtures(day, keys)
            fx = apif_cache[day] or []
            home, _, away = r["game"].partition(" v ")
            match_f = max(fx, key=lambda x: sim(home, x["teams"]["home"]["name"]) + sim(away, x["teams"]["away"]["name"]), default=None)
            if match_f and sim(home, match_f["teams"]["home"]["name"]) + sim(away, match_f["teams"]["away"]["name"]) >= 1.3:
                st = ((match_f.get("fixture") or {}).get("status") or {}).get("short")
                sc = match_f.get("score") or {}
                ht_d = sc.get("halftime") or {}
                ft_d = sc.get("fulltime") or {}
                if st in ("FT", "AET", "PEN") and ht_d.get("home") is not None and ft_d.get("home") is not None:
                    ht = (int(ht_d["home"]), int(ht_d["away"]))
                    ft = (int(ft_d["home"]), int(ft_d["away"]))

        if ht and ft:
            g1 = ht[0] + ht[1]
            g2 = (ft[0] + ft[1]) - g1
            odds = float(r["sb_2h_odds"])
            won = g2 > g1
            r["ht_score"] = f"{ht[0]}:{ht[1]}"
            r["ft_score"] = f"{ft[0]}:{ft[1]}"
            r["g1"] = str(g1)
            r["g2"] = str(g2)
            r["result"] = "WON" if won else "LOST"
            r["pnl_1u"] = f"{(odds - 1.0):+.2f}" if won else "-1.00"
        else:
            r["result"] = "PENDING"

    with open(CSV_PATH, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        w.writeheader()
        w.writerows(rows)

    from collections import defaultdict
    by_t = defaultdict(lambda: [0, 0, 0.0])
    tot_s = tot_w = 0
    tot_pnl = 0.0
    for r in rows:
        res = r.get("result")
        if res in ("WON", "LOST"):
            pnl = float(r["pnl_1u"])
            by_t[r["tier"]][0] += 1
            by_t[r["tier"]][1] += int(res == "WON")
            by_t[r["tier"]][2] += pnl
            tot_s += 1
            tot_w += int(res == "WON")
            tot_pnl += pnl

    print(f"=== HSH PAPER TEST SUMMARY (settled={tot_s}/{len(rows)}) ===")
    if tot_s:
        print(f"OVERALL: {tot_w}/{tot_s} ({tot_w/tot_s:.1%}) | PnL: {tot_pnl:+.2f}u | ROI: {tot_pnl/tot_s:+.1%}")
        for tier, (n, w_, pnl) in sorted(by_t.items()):
            print(f"  {tier:14s}: {w_}/{n} ({w_/n:.1%}) | PnL: {pnl:+.2f}u | ROI: {pnl/n:+.1%}")
    else:
        print("No settled matches yet.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--grade", action="store_true", help="Grade settled matches in the paper-test CSV")
    args = ap.parse_args()
    if args.grade:
        run_grade()
    else:
        run_init()
