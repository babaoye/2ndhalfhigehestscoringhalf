"""HALF-TIME 'HIGHEST SCORING HALF = 2nd half' PAPER TEST - no money, nothing booked.

Backtest (oddsportal_bt/hsh_backtest.py, 212k games): once the 1st-half score is known, the chance that the
2nd half has MORE goals depends on the half-time goals and the pre-match draw chance (low draw = goals expected).
This logs, for every SportyBet game at half-time, SportyBet's live price for market 52 "2nd half" next to that
backtest chance, and marks BET when price >= 1.05 x break-even. Settled later from final scores.

  python ht_paper.py watch [--until 2026-11-29T23:59]   loop: pre-match snapshot + half-time log every 3 min
  python ht_paper.py settle                               fill in results (SportyBet results, then API-Football)
  python ht_paper.py report                               BET rows vs non-BET rows, won% vs price
"""
import csv, collections, ctypes, json, os, re, sys, time
from datetime import datetime, timedelta
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "ht_paper.csv")
PRE = os.path.join(HERE, "ht_prematch.json")
GAMES = os.path.join(HERE, "..", "oddsportal_bt", "reports", "hsh_games.csv")
SB = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/129.0.0.0 Safari/537.36",
      "Accept": "application/json, text/plain, */*", "Referer": "https://www.sportybet.com/ng/sport/football/live_list",
      "Origin": "https://www.sportybet.com", "OperId": "2"}
API = "https://www.sportybet.com/api/ng/factsCenter"
BAN = ["srl", "simulated", "esoccer", "efootball", "virtual", "women", "u17", "u18", "u19", "u20", "u21", "u23", "youth", "reserve", "friendl"]
COLS = ["logged", "eventId", "kickoff", "league", "game", "ht", "ht_goals", "p_draw", "profile", "rate", "price", "breakeven",
        "edge", "flag", "eq_price", "h1_price", "ft", "result"]
EDGE = 1.05


def profile(pd):
    return "goals" if pd < 0.22 else ("normal" if pd < 0.27 else "tight")


def rate_table():
    """P(2nd half goals > 1st half goals | HT goals, profile) from the backtest games (all seasons)."""
    c = collections.defaultdict(lambda: [0, 0])
    for r in csv.DictReader(open(GAMES, encoding="utf-8")):
        g1 = int(r["g1"])
        k = (min(g1, 3), profile(float(r["pd"])))
        c[k][0] += 1
        c[k][1] += int(r["g2"]) > g1
    return {k: w / n for k, (n, w) in c.items() if n >= 300}


def get(url, tries=3):
    for i in range(tries):
        try:
            return requests.get(url, headers=SB, timeout=25).json()
        except Exception:
            time.sleep(5 * (i + 1))
    return {}


def fair(outs):
    t = sum(1 / v for v in outs.values())
    return {k: (1 / v) / t for k, v in outs.items()}


def banned(lg):
    return any(b in lg.lower() for b in BAN)


def snapshot_prematch(pre):
    """Store each upcoming game's de-vigged SportyBet 1X2 (kept until kick-off, so the last one before kick-off wins)."""
    now = time.time() * 1000
    for page in range(1, 40):
        d = get(f"{API}/pcUpcomingEvents?sportId=sr%3Asport%3A1&marketId=1&pageSize=100&pageNum={page}")
        tours = (d.get("data") or {}).get("tournaments") or []
        if not tours:
            break
        for t in tours:
            lg = f"{t.get('categoryName')} - {t.get('name')}"
            for e in t.get("events") or []:
                if banned(lg) or e.get("estimateStartTime", 0) - now > 6 * 3600 * 1000:
                    continue
                m = next((m for m in e.get("markets") or [] if str(m.get("id")) == "1"), None)
                outs = {o["desc"]: float(o["odds"]) for o in (m or {}).get("outcomes") or [] if o.get("odds")}
                if len(outs) == 3:
                    p = fair(outs)
                    pre[e["eventId"]] = {"pd": round(p["Draw"], 4), "ph": round(p["Home"], 4), "pa": round(p["Away"], 4),
                                         "ko": e["estimateStartTime"], "lg": lg}
    json.dump(pre, open(PRE, "w"))


def load():
    return list(csv.DictReader(open(LOG, encoding="utf-8"))) if os.path.exists(LOG) else []


def save(rows):
    with open(LOG, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, COLS)
        w.writeheader()
        w.writerows(rows)


def log_halftimes(pre, rates):
    rows = load()
    seen = {r["eventId"] for r in rows}
    d = get(f"{API}/liveOrPrematchEvents?sportId=sr:sport:1&_t={int(time.time()*1000)}")
    added = []
    for t in d.get("data") or []:
        lg = f"{t.get('categoryName')} - {t.get('name')}"
        for e in t.get("events") or []:
            if e.get("matchStatus") != "HT" or e["eventId"] in seen or banned(lg) or e["eventId"] not in pre:
                continue
            sc = e.get("setScore") or ""
            if sc.count(":") != 1:
                continue
            hs, as_ = (int(v) for v in sc.split(":"))
            g1 = hs + as_
            pr = pre[e["eventId"]]
            prof = profile(pr["pd"])
            rate = rates.get((min(g1, 3), prof))
            dd = get(f"{API}/event?eventId={e['eventId']}").get("data") or {}
            # SportyBet pulls market 52 at the break. Same bet: 2nd half > 1st half  <=>  match total Over (2*g1 + 0.5)
            line = f"total={2 * g1 + 0.5:g}"
            m = next((m for m in dd.get("markets") or [] if str(m.get("id")) == "18" and m.get("specifier") == line
                      and m.get("status", 0) == 0), None)
            outs = {o.get("desc"): float(o["odds"]) for o in (m or {}).get("outcomes") or []
                    if o.get("isActive", 1) and float(o.get("odds") or 0) > 1}
            price = outs.get(f"Over {2 * g1 + 0.5:g}")
            if not rate or not price:
                continue
            be = 1 / rate
            row = {"logged": f"{datetime.now():%Y-%m-%d %H:%M}", "eventId": e["eventId"],
                   "kickoff": f"{datetime.fromtimestamp(pr['ko']/1000):%Y-%m-%d %H:%M}", "league": lg,
                   "game": f"{e['homeTeamName']} v {e['awayTeamName']}", "ht": sc, "ht_goals": g1, "p_draw": pr["pd"],
                   "profile": prof, "rate": round(rate, 4), "price": price, "breakeven": round(be, 2),
                   "edge": round(rate * price - 1, 4), "flag": "BET" if price >= EDGE * be else "",
                   "eq_price": f"Over {2 * g1 + 0.5:g}", "h1_price": outs.get(f"Under {2 * g1 + 0.5:g}", ""), "ft": "", "result": ""}
            rows.append(row)
            seen.add(e["eventId"])
            added.append(row)
    save(rows)
    for r in added:
        print(f"  {r['logged'][11:]} HT {r['ht']} {r['profile']:>6} | real {float(r['rate']):.0%} need {r['breakeven']} | SportyBet {r['eq_price']} @ {r['price']}"
              f" | edge {float(r['edge']):+.0%} {r['flag']} | {r['game']} ({r['league']})")
    return len(added)


def watch(until):
    try:
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)  # keep the PC awake
    except Exception:
        pass
    rates = rate_table()
    print("backtest chances (HT goals, profile):", {f"{k[0]}-{k[1]}": f"{v:.0%}" for k, v in sorted(rates.items())})
    pre = json.load(open(PRE)) if os.path.exists(PRE) else {}
    last_pre = 0
    while datetime.now() < until:
        try:
            if time.time() - last_pre > 1800:
                snapshot_prematch(pre)
                last_pre = time.time()
                print(f"{datetime.now():%a %H:%M} pre-match prices held for {len(pre)} games", flush=True)
            log_halftimes(pre, rates)
        except Exception as ex:
            print(f"{datetime.now():%H:%M} error: {ex}", flush=True)
        sys.stdout.flush()
        time.sleep(180)


def settle():
    """Final scores from SportyBet's results list (by day); a game is settled once it shows a full-time score."""
    rows = load()
    todo = [r for r in rows if not r["result"]]
    done = 0
    for r in todo:
        dd = get(f"{API}/event?eventId={r['eventId']}").get("data") or {}
        if not dd or dd.get("matchStatus") in ("H1", "HT", "H2", "Not start", None) or dd.get("status") in (0, 1):
            continue
        sc = dd.get("setScore") or ""
        gs = dd.get("gameScore") or []
        if sc.count(":") != 1 or len(gs) < 2:
            continue
        fh, fa = (int(v) for v in sc.split(":"))
        h1 = sum(int(v) for v in gs[0].split(":"))
        h2 = sum(int(v) for v in gs[1].split(":"))
        r["ft"] = sc
        r["result"] = "WON" if h2 > h1 else "LOST"
        done += 1
    save(rows)
    print(f"settled {done} | open {sum(not r['result'] for r in rows)} | total {len(rows)}")


def report():
    rows = [r for r in load() if r["result"]]
    for lab, sel in (("BET (price >= 1.05 x break-even)", [r for r in rows if r["flag"] == "BET"]),
                     ("not flagged", [r for r in rows if r["flag"] != "BET"])):
        if not sel:
            print(f"{lab}: none settled yet")
            continue
        w = sum(r["result"] == "WON" for r in sel)
        pr = sum(float(r["price"]) - 1 if r["result"] == "WON" else -1 for r in sel)
        exp = sum(float(r["rate"]) for r in sel) / len(sel)
        print(f"{lab}: {len(sel)} | won {w/len(sel):.0%} (backtest said {exp:.0%}) | profit at 1 unit {pr:+.2f} ({pr/len(sel):+.1%})")
    by = collections.defaultdict(list)
    for r in rows:
        by[(r["ht_goals"], r["profile"])].append(r)
    for k, sel in sorted(by.items()):
        w = sum(r["result"] == "WON" for r in sel)
        avgp = sum(float(r["price"]) for r in sel) / len(sel)
        print(f"  HT goals {k[0]} {k[1]:>6}: n={len(sel)} won {w/len(sel):.0%} (backtest {float(sel[0]['rate']):.0%}) avg SportyBet price {avgp:.2f}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "report"
    if cmd == "watch":
        u = sys.argv[sys.argv.index("--until") + 1] if "--until" in sys.argv else "2026-11-29T23:59"
        watch(datetime.fromisoformat(u))
    elif cmd == "settle":
        settle()
    else:
        report()
