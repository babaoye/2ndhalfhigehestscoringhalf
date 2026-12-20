"""Long-shot ticket from Tier 1 + Tier 2 legs only (user rule 2026-12-19): strongest first, until the odds reach TARGET.
Pool: today's tier file (tiers.py), Tier 1 favourites (fav_t1.py), football stat legs (fb_stats_all, tiered with the same rule).
Score = ln(est) / ln(price): the chance kept per unit of odds added (closer to 0 = better). Max CAP legs of one type.
Every price rechecked on SportyBet just before booking.

  python longshot.py [TARGET=400000] [--book]
  python longshot.py 1e12 --tier=1 --book    one ticket of Tier 1 legs only (then --tier=2: Tier 2 only, no game repeated)
"""
import csv, datetime as dt, json, math, re, sys, time
from collections import defaultdict
from book_batch import price_now, book

TARGET = float(next((a for a in sys.argv[1:] if not a.startswith("-")), 400000))
D, CAP = __import__("os").environ.get("LS_DATE", str(dt.date.today())), 12
cut = (dt.datetime.now() + dt.timedelta(minutes=25)).strftime("%Y-%m-%d %H:%M")
src = open("validate_legs.py", encoding="utf-8").read()
exec(src[src.index("def typ("):src.index("def record(")])
rec = defaultdict(lambda: [0, 0])
for t, o, w in TR:
    rec[t][0] += w; rec[t][1] += 1


FDC = json.load(open("reports/fd_calib.json"))  # fd_backtest.py: 53k matches, real win rate by leg type x model band


FSC = json.load(open("reports/fs_calib.json"))  # fs_backtest.py: live model2 replayed on 31.8k FootyStats matches, 22 leagues
FS_LG = {"England - Championship": "england-championship", "England - Premier League": "england-premier-league",
         "Italy - Serie B": "italy-serie-b", "Italy - Serie A": "italy-serie-a", "Spain - LaLiga 2": "spain-segunda-division",
         "Spain - LaLiga": "spain-la-liga", "Netherlands - Eredivisie": "netherlands-eredivisie", "Germany - Bundesliga": "germany-bundesliga",
         "Germany - 2. Bundesliga": "germany-2-bundesliga", "Turkiye - Super Lig": "turkey-super-lig", "Portugal - Liga Portugal": "portugal-liga-nos",
         "Greece - Super League": "greece-super-league", "Romania - Superliga": "romania-liga-i", "Switzerland - Super League": "switzerland-super-league",
         "Scotland - Premiership": "scotland-premiership", "Japan - J1 League": "japan-j1-league", "Belgium - Pro League": "belgium-pro-league",
         "Norway - Eliteserien": "norway-eliteserien", "France - Ligue 1": "france-ligue-1", "Czechia - 1. Liga": "czech-republic-first-league",
         "Poland - Ekstraklasa": "poland-ekstraklasa", "Denmark - Superliga": "denmark-superliga"}
MKS = {"166": ("corners", "ft", "tot"), "900300": ("corners", "ft", "team"), "900301": ("corners", "ft", "team"),
       "900393": ("sot", "ft", "tot"), "900546": ("sot", "ft", "team"), "900547": ("sot", "ft", "team"),
       "139": ("cards", "ft", "tot"), "900304": ("cards", "ft", "team"), "900305": ("cards", "ft", "team"),
       "152": ("cards", "h1", "tot"), "900306": ("cards", "h1", "team"), "900307": ("cards", "h1", "team"),
       "900342": ("fouls", "ft", "tot"), "900544": ("fouls", "ft", "team"), "900545": ("fouls", "ft", "team"),
       "18": ("goals", "ft", "tot"), "19": ("goals", "ft", "team"), "20": ("goals", "ft", "team"),
       "68": ("goals", "h1", "tot"), "69": ("goals", "h1", "team"), "70": ("goals", "h1", "team")}


def fs_tier(r):
    """FootyStats calibration for a football stat leg, or None if this market/league was not in that test.
    Pooled real win rate in the leg's model band (200+ games), capped by its own league's 80%+ record (150+ games)."""
    key = MKS.get(str(r.get("marketId")))
    slug = FS_LG.get(r.get("lg") or r.get("league") or "")
    if not key or not slug or "model" not in r:
        return None
    side = r["pick"].split()[0]
    k = f"{key[0]}/{key[1]}/{key[2]} {side}"
    m = r["model"]
    w, n = FSC.get(k, {}).get("0.90+" if m >= .90 else f"{math.floor(m * 20) / 20:.2f}", [0, 0])
    if n < 200:
        return None
    est = w / n
    lw, ln = FSC.get(f"{slug} | {k}", {}).get("0.80+", [0, 0])
    if m >= .80 and ln >= 150:
        est = min(est, lw / ln)
    return (1 if est >= .82 else 2 if est >= .78 else None), est


def tier_of(t, model, r=None):
    fs = fs_tier(r) if r else None
    if fs:
        return fs
    w, n = rec[t]
    est = (w + 6 * min(model, 0.80)) / (n + 6)
    band = "0.90+" if model >= .90 else f"{math.floor(model * 20) / 20:.2f}"
    fw, fn = FDC.get(t, {}).get(band, [0, 0])
    if fn >= 200:  # thousands of real matches beat our small tracker sample; tracker only vetoes a type it shows clearly losing
        est = fw / fn
        if n >= 8 and w / n < est - 0.10:
            est = min(est, (w + 6 * est) / (n + 6))
        tier = 1 if est >= .82 else 2 if est >= .78 else None
        if tier == 1 and r is not None and (r.get("lg") or r.get("league") or "") not in FS_LG:
            tier = 2  # rule 2026-12-20 (Adelaide): a league never backtested cannot be Tier 1, however good the leg type
        return tier, est
    # no large-sample backtest for this type (e.g. 1st-half bookings): tracker alone can reach Tier 2 at most (rule 2026-12-19)
    return (2 if est >= .78 and n >= 8 else None), est


pool = {}
def add(r):
    if r["ko"] >= cut and r["eventId"] not in pool or (r["ko"] >= cut and r["est"] > pool[r["eventId"]]["est"]):
        pool[r["eventId"]] = r

try:
    T = json.load(open(f"reports/booked_tiers_{D}.json"))  # tiers.py already caps tracker-only types at Tier 2
except FileNotFoundError:  # tier file is optional: the scans below carry their own calibrated tiers
    T = {}
for k in ("tier1", "tier2"):
    for r in T.get(k, {}).get("legs", []):
        add({**r, "tier": int(k[-1])})
try:
    for r in json.load(open(f"reports/fav_t1_{D}.json"))["legs"]:
        add({**r, "market": r["pick"], "type": "football favourite (OddsPortal 86%/394)", "est": 0.84, "tier": 1, "sport": "football"})
except FileNotFoundError:
    pass
UNTESTED = re.compile(r"goal kick|throw|foul|free kick|saves", re.I)  # stat markets with no tracker record (typ() would misread them)
for r in json.load(open(f"reports/fb_stats_all_{D}.json")):
    if UNTESTED.search(r["market"]):
        continue
    t = typ(r["market"] + " - " + r["pick"], r.get("league", ""), "football")
    if t == "football 1H match goals Over" and r["price"] > 1.35:
        continue  # 13/14 record was all at 1.13-1.35
    tr, est = tier_of(t, r["model"], r)
    if tr:
        add({**r, "now": r["price"], "type": t, "est": est, "tier": tr, "sport": "football"})

NHC = json.load(open("reports/nhl_calib.json"))  # nhl_backtest.py: 6,560 NHL games, regular time
EHC = json.load(open("reports/euhockey_calib.json"))  # eu_hockey_backtest.py: 30k OddsPortal games, 16 leagues, regular time
HK_LG = {"Russia - KHL": "russia/khl", "Russia - VHL": "russia/vhl", "Germany - DEL": "germany/del", "Germany - DEL 2": "germany/del2",
         "Austria - ICE Hockey League": "austria/ice-hockey-league", "Czechia - Extraliga": "czech-republic/extraliga",
         "Finland - Liiga": "finland/liiga", "Finland - Mestis": "finland/mestis", "Sweden - SHL": "sweden/shl",
         "Sweden - HockeyAllsvenskan": "sweden/hockeyallsvenskan", "Switzerland - National League": "switzerland/national-league",
         "Switzerland - Swiss League": "switzerland/swiss-league", "Slovakia - Extraliga": "slovakia/extraliga",
         "Denmark - Superisligaen": "denmark/metal-ligaen", "Denmark - Metal Ligaen": "denmark/metal-ligaen",
         "Norway - Eliteserien": "norway/eliteserien", "USA - AHL": "usa/ahl"}


def hk_tier(r, kind, side):
    """real win rate for a hockey leg: NHL legs -> NHL backtest; leagues in the OddsPortal backtest -> pooled band rate,
    capped by that league's own 80%+ record; leagues never backtested -> Tier 2 at most (Tier 1 needs a large backtest)."""
    m = r.get("model", 0)
    band = "0.90+" if m >= .90 else f"{math.floor(m * 20) / 20:.2f}"
    lg = r.get("lg") or r.get("league") or ""
    if lg == "USA - NHL":
        w, n = NHC.get(f"hockey {kind} {side}", {}).get(band, [0, 0])
        est = w / n if n >= 200 else 0
        return (1 if est >= .82 else 2 if est >= .78 else None), est
    w, n = EHC.get(f"hockey {kind} {side}", {}).get(band, [0, 0])
    est = w / n if n >= 200 else 0
    if lg in HK_LG:
        lw, ln = EHC.get(f"{HK_LG[lg]} | {kind} {side}", {}).get("0.80+", [0, 0])
        if ln >= 200 and m >= .80:
            est = min(est, lw / ln)
        return (1 if est >= .82 else 2 if est >= .78 else None), est
    return (2 if est >= .78 else None), est
try:
    for r in json.load(open(f"reports/hockey_picks_{D}.json")):
        kind = "match" if r["market"].startswith("Over/Under") else "team"
        tr, est = hk_tier(r, kind, r["pick"].split()[0])
        if True:
            if tr and r["ko"] >= cut and (r["eventId"] not in pool or pool[r["eventId"]]["est"] < est):
                pool[r["eventId"]] = {**r, "now": r["price"], "type": f"hockey {kind} {r['pick'].split()[0]}", "est": est, "tier": tr, "sport": "hockey"}
except FileNotFoundError:
    pass
TNC = json.load(open("reports/tennis_calib.json"))["model"]  # tennis_backtest.py: ~76k matches, fit 2016-22, judged 2023-26
try:  # tennis total-games legs: real win rate at the RAW model chance (player Over ~82% -> ~87%; player Under is over-confident)
    for r in json.load(open(f"reports/tennis_picks_{D}.json")):
        if r.get("raw") is None:
            continue
        side = r["pick"].split()[0].lower()
        lo = max([b for b in (0.70, 0.75, 0.80, 0.85, 0.90) if r["raw"] >= b], default=None)
        n, wr, _ = TNC.get(f"{r['stat']} {side} {lo:.2f}", [0, 0, 0]) if lo else (0, 0, 0)
        if n >= 200:
            est = wr
            tr = 1 if est >= .82 else 2 if est >= .78 else None
            who = "match" if r["stat"] == "tot" else "player"
            if tr and r["ko"] >= cut and (r["eventId"] not in pool or pool[r["eventId"]]["est"] < est):
                pool[r["eventId"]] = {**r, "now": r["price"], "type": f"tennis {who} games {side}", "est": est, "tier": tr, "sport": "tennis"}
except FileNotFoundError:
    pass
try:  # gap_picks.py: markets that passed gaps_backtest.py (DC, AH +1.5, 2H goals, booking points...), already tiered there
    for r in json.load(open(f"reports/gap_picks_{D}.json")):
        if r.get("tier") and r["ko"] >= cut and (r["eventId"] not in pool or pool[r["eventId"]]["est"] < r["est"]):
            pool[r["eventId"]] = {**r, "gap": True}
except FileNotFoundError:
    pass
try:  # cricket_picks.py: "Both teams to score X" (T20), tiered there from cricket_backtest.py
    for r in json.load(open(f"reports/cricket_picks_{D}.json")):
        if r.get("tier") and r["ko"] >= cut and (r["eventId"] not in pool or pool[r["eventId"]]["est"] < r["est"]):
            pool[r["eventId"]] = {**r, "gap": True}
except FileNotFoundError:
    pass
for r in pool.values():  # football stat legs: re-tier with football-data; hockey legs from the tier file: NHL calibration
    if r.get("sport") == "football" and "model" in r and r.get("type", "").startswith("football") and "favourite" not in r.get("type", "") and not r.get("gap"):
        r["tier"], r["est"] = tier_of(r["type"], r["model"], r)
    if r.get("type", "") == "football 1H match goals Over":
        r["tier"] = None
    if r.get("sport") == "hockey" and r.get("type", "") in ("hockey Under", "hockey Over", ""):
        kind = "match" if (r.get("market") or "").startswith("Over/Under") else "team"
        r["type"] = f"hockey {kind} {r['pick'].split()[0]}"
        r["tier"], r["est"] = hk_tier(r, kind, r["pick"].split()[0])
SPORTS = next((a.split("=")[1].split(",") for a in sys.argv if a.startswith("--sports=")), None)
TIER = int(next((a.split("=")[1] for a in sys.argv if a.startswith("--tier=")), 0))  # user rule 2026-12-19: never mix tiers on one ticket
pool = {k: r for k, r in pool.items() if r.get("tier") and (not SPORTS or r.get("sport") in SPORTS) and (not TIER or r["tier"] == TIER)}
if TIER:  # each game on one ticket only: skip games already on another ticket booked today
    taken = set()
    # every BOOKED ticket file of the day (tier0/1/2_ticket, tier1_all, tier1_combined ...), any tier, except this
    # run's own output; an unbooked dry run (code None) does not block games
    for f in __import__("glob").glob(f"reports/tier*_{D}.json"):
        if f.replace("\\", "/").endswith(f"tier{TIER}_ticket_{D}.json"):
            continue
        t = json.load(open(f))
        if t.get("code") or t.get("codes"):
            taken |= {r["eventId"] for r in t["legs"]}
    print(f"skipping {len(taken)} games already on booked tickets")
    pool = {k: r for k, r in pool.items() if k not in taken}
legs = list(pool.values())
for r in legs:
    r["score"] = math.log(r["est"]) / math.log(r["now"])
legs.sort(key=lambda r: (r["tier"], -r["score"]))
CAP = int(next((a.split('=')[1] for a in sys.argv if a.startswith('--cap=')), CAP))
print(f"pool: {len(legs)} Tier 1/2 legs not started ({sum(r['tier'] == 1 for r in legs)} Tier 1)")

ticket, odds, used = [], 1.0, defaultdict(int)
for r in legs:
    if odds >= TARGET: break
    if used[r["type"]] >= CAP: continue
    now = price_now(r); time.sleep(0.3)
    if not now or now < 1.15:
        print("  price gone:", r["game"]); continue
    r["now"] = now
    ticket.append(r); odds *= now; used[r["type"]] += 1
ticket.sort(key=lambda r: r["ko"])
ch = math.prod(r["est"] for r in ticket)
print(f"\n{len(ticket)} legs | odds {odds:,.0f} | 500 -> {500 * odds:,.0f} | all win ~1 in {1 / ch:,.0f} (tracker records) / 1 in {odds:,.0f} (SportyBet prices)")
for r in ticket:
    print(f"  T{r['tier']} {r['ko'][5:]} {r['game'][:38]:<38} | {(r.get('market') or '')[:28]:<28} {r['pick'][:12]:<12} @{r['now']:.2f} | {r['type'][:30]:<30} est {r['est']:.0%}")
print("types:", dict(used))
code = None
if "--book" in sys.argv and ticket and (TIER or odds >= TARGET):  # a single-tier ticket is booked whatever its odds
    code = book(ticket)[0]; print("BOOKED", code)
out = f"reports/tier{TIER}_ticket_{D}.json" if TIER else f"reports/longshot_{D}.json"
json.dump({"code": code, "odds": odds, "legs": ticket}, open(out, "w"), indent=1)
