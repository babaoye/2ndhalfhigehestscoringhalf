"""Live picks for the cricket market that passed cricket_backtest.py: "Both teams to score X" Yes (T20, SportyBet 1131).

Same model as the backtest, replayed over every Cricsheet match up to today (tracking/cricket/zips):
  each team's last 10 innings totals (runs scored, runs conceded) in that format and gender;
  mu = (team's runs + opponent's conceded) / 2, normal with sd = spread of past model errors;
  P(both reach X) = P(A >= X) * P(B >= X).
Tier = real win rate in the model band (reports/gaps_calib.json), capped by the competition's own 80%+ record;
competitions not in Cricsheet data (e.g. Vijay Hazare, SA20, Super Smash, ILT20) are capped at Tier 2. SRL (virtual) skipped.
A line is kept only if price >= 1.20 and our chance is 0-15 points above 1/price; best line per game.

  python cricket_picks.py [--to YYYY-MM-DD]   -> reports/cricket_picks_{today}.json  (read by longshot.py)
Refresh the zips (other session's collector) to keep team form current.
"""
import argparse, collections, datetime as dt, json, math, statistics as S, time
from pathlib import Path

from book_favs import http, LAGOS
import cricket_backtest as CB

HERE = Path(__file__).parent
CAL = json.load(open(HERE / "reports" / "gaps_calib.json"))
KEY = "cricket | both teams to score X Yes (T20)"
COMP = {"Big Bash League": "bbl", "Indian Premier League": "ipl", "Pakistan Super League": "psl", "Caribbean Premier League": "cpl",
        "Bangladesh Premier League": "bpl", "The Hundred": "hundred", "T20 International": "t20i", "T20I": "t20i",
        "Twenty20 International": "t20i"}
Phi = lambda x: 0.5 * (1 + math.erf(x / math.sqrt(2)))


def band(p):
    return "0.90+" if p >= .90 else f"{math.floor(p * 20) / 20:.2f}"


def build_form():
    runs = collections.defaultdict(lambda: collections.deque(maxlen=10))
    conc = collections.defaultdict(lambda: collections.deque(maxlen=10))
    resid = collections.defaultdict(lambda: collections.deque(maxlen=2000))
    last = None
    for m in CB.load():
        fg = (m["fmt"], m["gender"]); last = m["date"]
        if len(m["inns"]) != 2:
            continue
        t1, t2 = m["inns"][0]["team"], m["inns"][1]["team"]
        A, CBq = runs[(fg, t1)], conc[(fg, t2)]
        if len(A) >= 5 and len(CBq) >= 5:
            resid[fg].append(m["inns"][0]["runs"] - (S.mean(A) + S.mean(CBq)) / 2)
        for bt, bw, r in ((t1, t2, m["inns"][0]["runs"]), (t2, t1, m["inns"][1]["runs"])):
            runs[(fg, bt)].append(r); conc[(fg, bw)].append(r)
    return runs, conc, resid, last


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--to", default=str(dt.date.today() + dt.timedelta(days=3)))
    a = ap.parse_args()
    runs, conc, resid, last = build_form()
    print(f"form built from Cricsheet up to {last:%Y-%m-%d}")
    end = dt.datetime.combine(dt.date.fromisoformat(a.to), dt.time(23, 59)).timestamp()
    now = time.time() + 30 * 60
    evs = []
    for page in range(1, 6):
        d = (http(f"https://www.sportybet.com/api/ng/factsCenter/pcUpcomingEvents?sportId=sr%3Asport%3A21&marketId=1&pageSize=100&pageNum={page}").get("data") or {})
        for t in d.get("tournaments") or []:
            evs += t.get("events") or []
        if not d.get("tournaments"):
            break
    legs = []
    for e in evs:
        tour = ((e.get("sport") or {}).get("category") or {}).get("tournament", {}).get("name", "")
        cat = ((e.get("sport") or {}).get("category") or {}).get("name", "")
        if "SRL" in tour or not now <= e.get("estimateStartTime", 0) / 1000 <= end:
            continue
        try:
            mk = (http(f"https://www.sportybet.com/api/ng/factsCenter/event?eventId={e['eventId']}&productId=3").get("data") or {}).get("markets") or []
        except RuntimeError:  # one game SportyBet will not serve must not stop the scan (seen 2026-12-22)
            print("  SKIP (no SportyBet page):", e.get("eventId")); continue
        specs = " ".join(m.get("specifier") or "" for m in mk)
        fmt = "T20" if "maxovers=20" in specs else ("ODI" if "maxovers=50" in specs else None)
        if fmt != "T20":
            continue
        gender = "female" if "women" in (tour + cat).lower() else "male"
        fg = (fmt, gender)
        h, w = e["homeTeamName"], e["awayTeamName"]
        A, B, CA, CBq, R = runs[(fg, h)], runs[(fg, w)], conc[(fg, h)], conc[(fg, w)], resid[fg]
        if min(len(A), len(B), len(CA), len(CBq)) < 5 or len(R) < 200:
            continue  # team names not found in Cricsheet, or too little history
        mu1, mu2, sd = (S.mean(A) + S.mean(CBq)) / 2, (S.mean(B) + S.mean(CA)) / 2, S.pstdev(R)
        comp = COMP.get(tour) or ("t20i" if "international" in (tour + cat).lower() else None)
        tag = f"{comp}-{fmt}-{gender}" if comp else None
        best = None
        for m in mk:
            if str(m.get("id")) != "1131":
                continue
            X = int((m.get("specifier") or "milestone=0").split("=")[1])
            o = next((o for o in m["outcomes"] if o["desc"] == "Yes" and o.get("odds") and float(o["odds"]) > 1), None)
            if not o:
                continue
            price = float(o["odds"])
            p = (1 - Phi((X - 0.5 - mu1) / sd)) * (1 - Phi((X - 0.5 - mu2) / sd))
            wv, nv = CAL.get(KEY, {}).get(band(p), [0, 0])
            if nv < 200 or price < 1.20 or not 0 <= p - 1 / price <= 0.15:
                continue
            est = wv / nv
            if tag:
                lw, ln = CAL.get(f"cricket @ {tag} | both teams to score X Yes (T20)", {}).get("0.80+", [0, 0])
                if p >= .80 and ln >= 150:
                    est = min(est, lw / ln)
            tier = 1 if est >= .82 else 2 if est >= .78 else None
            if tier == 1 and not tag:
                tier = 2  # competition not in our data
            if not tier:
                continue
            r = {"ko": dt.datetime.fromtimestamp(e["estimateStartTime"] / 1000, LAGOS).strftime("%Y-%m-%d %H:%M"), "lg": f"{cat} - {tour}",
                 "game": f"{h} v {w}", "market": m.get("desc"), "pick": "Yes", "price": price, "now": price, "model": p, "book": 1 / price,
                 "eventId": e["eventId"], "marketId": "1131", "specifier": m.get("specifier") or "", "outcomeId": o["id"],
                 "type": "cricket both teams to score X", "est": est, "tier": tier, "sport": "cricket", "mu": [round(mu1), round(mu2)]}
            score = (tier, -math.log(est) / math.log(price))
            if best is None or score < best[0]:
                best = (score, r)
        if best:
            legs.append(best[1])
    legs.sort(key=lambda r: (r["tier"], r["ko"]))
    print(f"{len(evs)} SportyBet cricket events; {len(legs)} qualifying legs ({sum(r['tier'] == 1 for r in legs)} Tier 1)")
    for r in legs:
        print(f"  T{r['tier']} {r['ko'][5:]} {r['game'][:40]:<40} {r['lg'][:30]:<30} | {r['market']:<26} Yes @{r['price']:.2f} "
              f"| model {r['model']:.0%} (avg {r['mu'][0]}/{r['mu'][1]}) real {r['est']:.0%}")
    (HERE / "reports" / f"cricket_picks_{dt.date.today()}.json").write_text(json.dumps(legs, indent=1))


if __name__ == "__main__":
    main()
