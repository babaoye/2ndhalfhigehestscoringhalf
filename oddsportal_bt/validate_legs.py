"""Strict validation of candidate jackpot legs, then the best ticket within a chance limit.

Every leg must pass ALL of:
  1. SportyBet: market open, current price, real start time (>= now + MINS), not live.
  2. Identity: same fixture in API-Football / API-Basketball / API-Hockey (teams match, status NS); tennis via Sportradar.
  3. Leg backtest: how often THIS pick/line would have won in each side's own recent matches (Sportradar results).
  4. Price-band record: our tracker's record for this leg TYPE at a similar price (+-0.12).
  5. Edge: every estimate above SportyBet's implied chance.
Leg chance p = the LOWEST of (type record, price-band record, leg backtest), each shrunk toward SportyBet's implied chance.

  python validate_legs.py <legs.json> [max_chance=4800] [mins=20] [--book]
"""
import csv, datetime as dt, json, math, re, sys, time
from book_favs import http, apif_keys, apif_fixtures, sim
from book_batch import book
from bb_picks import apib_games
from fb_stats_picks import sr, team_history, MK

SRC = sys.argv[1]
MAXCH = float(sys.argv[2]) if len(sys.argv) > 2 and not sys.argv[2].startswith("-") else 4800
MINS = int(sys.argv[3]) if len(sys.argv) > 3 and not sys.argv[3].startswith("-") else 20
BOOK = "--book" in sys.argv
keys = apif_keys()
NOW = dt.datetime.now()


# ---------- tracker record by type and price ----------
def typ(pick, league, sport):
    g, lg, s = pick.lower(), league.lower(), sport.lower()
    side = "Under" if " - under" in g or g.startswith("under") else "Over" if " - over" in g or g.startswith("over") else "other"
    half = "1H " if re.search(r"1st half|1st-half|first half", g) else ""
    # sport field first, then market text ("incl. overtime" = basketball) BEFORE league-name guesses
    # (bug fixed 2026-12-08: basketball leagues "Korisliiga"/"Extraliga" were being counted as hockey)
    if s in ("tennis", "hockey", "basketball", "football", "rugby"): sp = s
    elif re.search(r"challenger|atp|wta|itf", lg) or g.startswith("total games"): sp = "tennis"
    elif "incl. overtime" in g or re.search(r"basket|nba|euroleague|eurocup|b league|nbb|\blnb|lega a|acb|kbl|bbl|plk", lg): sp = "basketball"
    elif re.search(r"nhl|khl|vhl|\bliiga\b|\bdel\b|hockey|shl|ahl|extraliga", lg): sp = "hockey"
    elif s == "rugby": sp = "rugby"
    else: sp = "football"
    if sp == "football":
        m = next((k for k in ("corner", "booking", "offside", "shots on target") if k in g), None)
        if not m:
            g2 = re.sub(r"^1st half - ", "", g)  # "1st half - Lens Over/Under" is a TEAM line
            m = "team goals" if re.search(r"^[^-]+ over/under", g2) and not g2.startswith("over/under") and "total" not in g2 \
                else "match goals" if "over/under" in g else "result/DC"
        return f"football {half}{m} {side}"
    if sp == "basketball":
        return f"basketball {half}{'match' if g.startswith('over/under') or g.startswith('1st half - over') else 'team'} {side}"
    return f"{sp} {half}{side}"


TR = []
seen = set()
for r in csv.DictReader(open("../tracking/picks_log.csv", encoding="utf-8")):
    k = (r["eventId"], r["marketId"], r["specifier"], r["outcomeId"])
    if r["result"] in ("WON", "LOST") and k not in seen and r["odds"]:
        seen.add(k)
        TR.append((typ(r["pick"], r["league"], r["sport"] if r["sport"] != "mixed" else ""), float(r["odds"]), r["result"] == "WON"))


def record(t, px, band=None):
    rows = [(o, w) for tt, o, w in TR if tt == t and (band is None or abs(o - px) <= band)]
    return sum(w for _, w in rows), len(rows)


def shrink(w, n, imp, k=4):
    return (w + k * imp) / (n + k)


# ---------- SportyBet ----------
def sb_event(eid):
    for i in range(6):
        try:
            d = http(f"https://www.sportybet.com/api/ng/factsCenter/event?eventId={eid}&productId=3").get("data") or {}
        except Exception:
            d = {}
        if d.get("markets"):
            return d
        time.sleep(3 + 3 * i)
    return {}


def sb_price(d, r):
    return next((float(o["odds"]) for m in d.get("markets") or [] if str(m.get("id")) == r["marketId"] and (m.get("specifier") or "") == (r["specifier"] or "")
                 for o in m.get("outcomes") or [] if o["id"] == r["outcomeId"] and o.get("isActive", 1)), None)


# ---------- identity ----------
cache = {}


def api_games(host, day):
    for k in keys:
        try:
            d = http(f"https://{host}/games?date={day}&timezone=Africa/Lagos", headers={"x-apisports-key": k, "Accept": "application/json"})
        except Exception:
            continue
        if not d.get("errors"):
            return d.get("response") or []
    return []


def vet(r, mi):
    h, a = r["game"].split(" v ", 1)
    if r["sport"] == "tennis":
        t = mi.get("teams") or {}
        s = sim(h, (t.get("home") or {}).get("name", "")) + sim(a, (t.get("away") or {}).get("name", ""))
        return ("OK Sportradar", True) if s >= 1.6 else ("FAIL Sportradar names", False)
    day = r["ko"][:10]
    k = (r["sport"], day)
    if k not in cache:
        cache[k] = (apif_fixtures(day, keys) if r["sport"] == "football" else apib_games(day, keys) if r["sport"] == "basketball"
                    else api_games(f"v1.{r['sport']}.api-sports.io", day)) or []
    G = cache[k]
    if not G:
        return "FAIL no API data for day", False
    sc = lambda f: sim(h, f["teams"]["home"]["name"]) + sim(a, f["teams"]["away"]["name"])
    best = sorted(G, key=sc, reverse=True)
    # prefer the senior fixture when a youth/reserve game has the same clubs (Napoli v Brugge U19 lesson)
    top = [f for f in best[:3] if sc(f) >= sc(best[0]) - 0.15 and not re.search(r"youth|u1\d|u2\d|women|reserve", f["league"]["name"], re.I)]
    f = top[0] if top else best[0]
    st = f["fixture"]["status"]["short"] if r["sport"] == "football" else f["status"]["short"]
    # both team names must match well (Tokyo Z was "vetted" against an Austria Cup game at the old 1.0 threshold)
    ok = sc(f) >= 1.3 and min(sim(h, f["teams"]["home"]["name"]), sim(a, f["teams"]["away"]["name"])) >= 0.55 and st == "NS"
    return (f"OK {f['league']['name']}" if ok else f"FAIL {f['teams']['home']['name']} v {f['teams']['away']['name']} {st}"), ok


# ---------- leg backtest from Sportradar results ----------
def lastx(uid, n):
    d = sr(f"stats_team_lastx/{uid}/{n}", 6 * 3600)
    return [m for m in ((d or {}).get("data") or {}).get("matches") or []
            if (m.get("result") or {}).get("home") is not None and not m.get("canceled") and not m.get("postponed")]


def side_vals(uid, m, key):
    """(for, against) of team uid in match m; key 'ft' (regulation) or 'res' (incl. OT) or 'p1'."""
    home = m["teams"]["home"].get("uid") == uid
    if key == "res":
        v = m["result"]
    else:
        v = (m.get("periods") or {}).get(key) or (m["result"] if key == "ft" else None)
    if not v or v.get("home") is None:
        return None
    return (v["home"], v["away"]) if home else (v["away"], v["home"])


def tennis_games(m):
    p = m.get("periods") or {}
    sets = [p[k] for k in ("p1", "p2", "p3", "p4", "p5") if k in p and p[k].get("home") is not None]
    if len(sets) < 2 or len(sets) > 3 or m.get("walkover") or m.get("retired"):
        return None
    return sum(s["home"] + s["away"] for s in sets)


def backtest(r, mi):
    """(hits, n, detail) for this pick in both sides' recent matches."""
    side, line = r["pick"].split()[0], float((r["specifier"] or "total=0").split("=")[1].split("|")[0])
    t = mi.get("teams") or {}
    hu, au = (t.get("home") or {}).get("uid"), (t.get("away") or {}).get("uid")
    if not hu or not au:
        return 0, 0, "no Sportradar team ids"
    vals = []
    if r["sport"] == "tennis":
        for u in (hu, au):
            vals += [g for g in (tennis_games(m) for m in lastx(u, 15)) if g is not None]
    elif r["sport"] in ("hockey", "basketball"):
        key = "ft" if r["sport"] == "hockey" else "res"
        mk = r["marketId"]
        who = "tot" if mk in ("18", "225") else "home" if mk in ("19", "227") else "away" if mk in ("20", "228") else None
        if who is None:
            return 0, 0, f"market {mk} not backtestable"
        for u, role in ((hu, "home"), (au, "away")):
            for m in lastx(u, 10):
                v = side_vals(u, m, key)
                if v is None:
                    continue
                if who == "tot":
                    vals.append(v[0] + v[1])
                elif who == role:
                    vals.append(v[0])          # this team's scoring
                else:
                    vals.append(v[1])          # opponent concedes
    elif r["sport"] == "football":
        if r["marketId"] not in MK:
            return 0, 0, f"market {r['marketId']} not backtestable"
        st, per, who = MK[r["marketId"]]
        for u, role in ((hu, "home"), (au, "away")):
            for row in team_history(u):
                v = (row.get(st) or {}).get(per)
                if v is None:
                    continue
                vals.append(v[0] + v[1] if who == "tot" else v[0] if who == role else v[1])
    else:
        return 0, 0, "sport not backtestable"
    if not vals:
        return 0, 0, "no history"
    hits = sum((x > line) if side == "Over" else (x < line) for x in vals)
    return hits, len(vals), f"avg {sum(vals) / len(vals):.1f} vs line {line:g}"


# ---------- run ----------
legs = json.load(open(SRC))
legs = legs.get("all", legs) if isinstance(legs, dict) else legs
cut = NOW + dt.timedelta(minutes=MINS)
out = []
print(f"{NOW:%H:%M} validating {len(legs)} legs (start >= {cut:%H:%M}, max chance 1 in {MAXCH:,.0f})\n")
for r in legs:
    why = []
    d = sb_event(r["eventId"])
    if not d:
        print(f"DROP  {r['game'][:40]:<40} SportyBet event not returned"); continue
    ko = dt.datetime.fromtimestamp(d.get("estimateStartTime", 0) / 1000)
    px = sb_price(d, r)
    live = d.get("matchStatus") not in (None, "", "Not start")
    if ko < cut or live:
        print(f"DROP  {r['game'][:40]:<40} starts {ko:%m-%d %H:%M} / status {d.get('matchStatus')}"); continue
    if not px or px < 1.15:
        print(f"DROP  {r['game'][:40]:<40} price gone ({px})"); continue
    r["now"], r["ko"] = px, f"{ko:%Y-%m-%d %H:%M}"
    imp = 1 / px
    mi = ((sr(f"match_info/{r['eventId'].split(':')[-1]}", 3600) or {}).get("data") or {}).get("match") or {}
    vtxt, vok = vet(r, mi)
    if not vok:
        print(f"DROP  {r['game'][:40]:<40} identity: {vtxt}"); continue
    t = typ(r.get("market", "") + " - " + r["pick"] if r["sport"] != "tennis" else r["pick"], r.get("lg", ""), r["sport"])
    tw, tn = record(t, px)
    bw, bn = record(t, px, 0.12)
    hw, hn, hdet = backtest(r, mi)
    est = {"type": shrink(tw, tn, imp), "band": shrink(bw, bn, imp), "legbt": shrink(hw, hn, imp)}
    p = min(est.values())
    if tn < 5: why.append(f"type unproven ({tw}/{tn})")
    if bn < 5: why.append(f"price band unproven ({bw}/{bn} near {px:.2f})")
    if hn < 8: why.append(f"leg backtest too thin ({hn})")
    if tn and tw / tn <= imp: why.append(f"type loses to odds ({tw}/{tn} vs {imp:.0%})")
    if bn and bw / bn <= imp: why.append(f"band loses to odds ({bw}/{bn} vs {imp:.0%})")
    if hn and hw / hn <= imp: why.append(f"leg backtest below odds ({hw}/{hn} vs {imp:.0%})")
    r.update(p=p, est=est, t=t, vet=vtxt, bt=f"{hw}/{hn} {hdet}", rec=f"type {tw}/{tn} band {bw}/{bn}")
    tag = "DROP " if why else "PASS "
    print(f"{tag} {r['ko'][5:]} {r['game'][:34]:<34} {r['pick'][:12]:<12} @{px:.2f} imp {imp:.0%} | type {tw}/{tn} band {bw}/{bn} "
          f"| leg bt {hw}/{hn} ({hdet}) | p {p:.0%} | {vtxt[:22]}" + (" | " + "; ".join(why) if why else ""))
    if not why:
        out.append(r)
    time.sleep(0.3)

out.sort(key=lambda r: math.log(r["p"]) / math.log(r["now"]), reverse=True)
sel, pw = [], 1.0
for r in out:
    if 1 / (pw * r["p"]) > MAXCH:
        break
    sel.append(r); pw *= r["p"]
sel.sort(key=lambda r: r["ko"])
odds = math.prod(r["now"] for r in sel)
print(f"\n{len(out)} legs passed every check. Best ticket within 1 in {MAXCH:,.0f}: {len(sel)} legs, odds {odds:,.0f}, "
      f"chance 1 in {1 / pw:,.0f} (SportyBet price says 1 in {odds:,.0f})")
for r in sel:
    print(f"  {r['ko'][5:]} {r['sport']:<10} {r['game'][:36]:<36} | {r.get('market', '')[:28]:<28} {r['pick'][:14]:<14} @{r['now']:.2f} p {r['p']:.0%} | {r['bt']}")
code = book(sel) if BOOK and sel else None
print("CODE", code)
json.dump({"code": code, "passed": out, "ticket": sel}, open(f"reports/validated_{NOW:%Y-%m-%d_%H%M}.json", "w"), indent=1, default=str)
