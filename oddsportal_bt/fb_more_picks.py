"""Live legs for the football goal markets tested in fb_more_bt.py (goal bounds, excluded goals, team multigoals,
X-or-O/U combos, goals in a row, lead by N, ...).

Model chance per outcome = market-implied Poisson from SportyBet's OWN 1X2 (id 1) + Over/Under 2.5 (id 18), de-vigged,
same model as the backtest. est = the backtest band's real win rate (worse of all games and TEST).
A leg is kept only if its band passed the tier (reports/fb_more_calib.json) and est x price >= 1.02 (value gate).

  python fb_more_picks.py [--tier 1|2] [--hours 36] [--book]  -> reports/fb_more_picks{_t2}_{date}.json
"""
import argparse, datetime as dt, json, math, re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from book_favs import http, sporty_all
from gaps_backtest import pmf, solve_lams
import fb_more_bt as F

HERE = Path(__file__).parent
CAL = json.load(open(HERE / "reports" / "fb_more_calib.json"))["markets"]
SH, SA = 0.447, 0.445  # 1st-half goal share, fitted on TRAIN (fb_more_bt output)
GB = {"450001": "match", "450002": "home", "450003": "away", "810001": "1H"}
EX = {"450004": "match", "450005": "home", "450006": "away", "810002": "1H"}
MG = {"549": "home", "550": "away", "552": "1H", "553": "2H"}
COMBO = {"854": ("Home", "Over"), "855": ("Home", "Under"), "856": ("Draw", "Over"), "857": ("Draw", "Under"),
         "858": ("Away", "Over"), "859": ("Away", "Under")}
ROW = re.compile(r"(Home Team|Away Team|Any Team) To Score (\d) or More Goals in a Row", re.I)
LEAD = re.compile(r"(Home Team|Away Team|Any Team) to lead by (\d) Goals? at any time", re.I)
WHO = {"home team": "home", "away team": "away", "any team": "any team"}


def key(m, o):
    mid, d, name = m["id"], o["desc"], m.get("desc") or m.get("name") or ""
    if mid in GB: return f"goal bounds {GB[mid]} {d}"
    if mid in EX: return f"excluded {EX[mid]} {d}"
    if mid in MG: return f"multigoals {MG[mid]} {d}"
    if mid == "56" and d == "Yes": return "home score both halves Yes"
    if mid == "57" and d == "Yes": return "away score both halves Yes"
    if mid in COMBO:
        t = re.search(r"total=([\d.]+)", m.get("specifier") or "")
        return t and f"{COMBO[mid][0]} or {COMBO[mid][1]} {t.group(1)} {d}"
    if mid == "900041": return f"no draw & GG {d}"
    if mid == "1179": return f"1H or FT result {d}"
    if mid == "13": return f"Away No Bet {d}"
    r = ROW.search(name)
    if r and d == "No": return f"{WHO[r.group(1).lower()]} {r.group(2)}+ goals in a row No"
    r = LEAD.search(name)
    if r and d == "No": return f"{WHO[r.group(1).lower()]} lead by {r.group(2)} at any time No"
    return None


def est_for(k, p, tier):
    c = CAL.get(k)
    if not c:
        return None
    start = c["T1_from"] if tier == 1 else (c["T2_from"] or c["T1_from"])
    if not start or p < float(start):
        return None
    b = c["bands"].get(F.band(p))
    if not b or b["n"] < 200:
        return None
    return min(b["won"] / b["n"], b["test_won"] / max(1, b["test_n"]) if b["test_n"] >= 50 else 1)


def fair_from(ms):
    x12, ou = None, None
    for m in ms:
        if m["id"] == "1" and len(m["outcomes"]) == 3:
            x12 = [1 / float(o["odds"]) for o in m["outcomes"]]
        if m["id"] == "18" and "total=2.5" in (m.get("specifier") or ""):
            d = {o["desc"].split()[0]: 1 / float(o["odds"]) for o in m["outcomes"]}
            if "Over" in d and "Under" in d:
                ou = d["Over"] / (d["Over"] + d["Under"])
    if not x12 or ou is None:
        return None
    s = sum(x12)
    return [x12[0] / s, x12[2] / s, ou]


def probs(fair):
    lh, la = solve_lams(np.array([fair]))[0]
    P = [pmf(np.array([lh * SH]), F._K), pmf(np.array([la * SA]), F._K),
         pmf(np.array([lh * (1 - SH)]), F._K), pmf(np.array([la * (1 - SA)]), F._K)]
    J = np.einsum("na,nb,nc,nd->nabcd", *P).reshape(1, -1).astype(np.float32)
    pr = dict(zip(F.EV_NAMES, (J @ F.EV_MAT)[0].tolist()))
    pA = float(J @ ((F.A_ + F.C_) < (F.B_ + F.D_)).astype(np.float32))
    pH = float(J @ ((F.A_ + F.C_) > (F.B_ + F.D_)).astype(np.float32))
    pr["Away No Bet Home"] = pH / (1 - pA); pr["Away No Bet Draw"] = 1 - pH / (1 - pA)
    n, S = F.seq_probs(np.array([lh]), np.array([la]))
    pr.update(dict(zip(n, S[0].tolist())))
    return pr


def scan(e, tier):
    try:
        d = http(f"https://www.sportybet.com/api/ng/factsCenter/event?eventId={e['eventId']}&productId=3")["data"]
    except Exception:
        return []
    ms = d.get("markets", [])
    fair = fair_from(ms)
    if not fair:
        return []
    pr = probs(fair)
    out = []
    for m in ms:
        for o in m.get("outcomes", []):
            if str(o.get("isActive", 1)) == "0":
                continue
            k = key(m, o)
            if not k or k not in pr:
                continue
            p, price = pr[k], float(o["odds"])
            est = est_for(k, p, tier)
            if est is None or est * price < 1.02:
                continue
            if tier == 1 and est < .82:
                continue
            out.append({"eventId": e["eventId"], "game": f"{e['homeTeamName']} v {e['awayTeamName']}", "tour": e["_tour"],
                        "start": e["estimateStartTime"], "marketId": m["id"], "specifier": m.get("specifier") or "",
                        "outcomeId": o["id"], "market": m.get("desc") or m.get("name"), "pick": o["desc"], "key": k,
                        "p": round(p, 4), "est": round(est, 4), "price": price, "value": round(est * price, 3),
                        "tier": tier})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tier", type=int, default=1)
    ap.add_argument("--hours", type=float, default=36)
    ap.add_argument("--book", action="store_true")
    a = ap.parse_args()
    now = dt.datetime.now().timestamp() * 1000
    evs = [e for e in sporty_all(1, "1") if not re.search(r"srl|simulated", e["_tour"], re.I)
           and now < e["estimateStartTime"] < now + a.hours * 3600e3]
    print(f"{len(evs)} football events in the next {a.hours:.0f}h", flush=True)
    with ThreadPoolExecutor(8) as ex:
        legs = [x for r in ex.map(lambda e: scan(e, a.tier), evs) for x in r]
    best = {}
    for x in sorted(legs, key=lambda x: (-x["est"], -x["value"])):
        best.setdefault(x["eventId"], x)  # one leg per game
    picks = sorted(best.values(), key=lambda x: -x["est"])
    day = dt.date.today().isoformat()
    f = HERE / "reports" / f"fb_more_picks{'' if a.tier == 1 else '_t2'}_{day}.json"
    f.write_text(json.dumps({"all_legs": legs, "picks": picks}, indent=1))
    print(f"{len(legs)} legs pass band + value gate, {len(picks)} games -> {f.name}")
    for x in picks:
        t = dt.datetime.fromtimestamp(x["start"] / 1000).strftime("%a %H:%M")
        print(f"  {t} {x['game'][:44]:44} {x['market'][:34]:34} {x['pick']:8} @{x['price']:<5} est {x['est']:.3f} val {x['value']:.3f}")
    if a.book and picks:
        import book_batch
        print(book_batch.book(picks))


if __name__ == "__main__":
    main()
