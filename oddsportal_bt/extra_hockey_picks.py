"""Live legs for ICE HOCKEY (non-NHL), RUGBY UNION and BASEBALL from the markets that passed hockeyplus_backtest.py
(reports/hockeyplus_calib.json, Flashscore history in tracking/fs_sports/fs_sports.db).

What it covers (so it does not repeat sports_model.py's hockey scan, which longshot.py tiers from euhockey_calib):
  * hockey, every non-NHL league with Flashscore history: 412 total incl. OT, 410 handicap incl. OT, 16 Asian handicap,
    14 European handicap (as the equal Asian line), 10 double chance, 1 1X2, 406 winner, 29 GG.
  * hockey 18 match total / 19-20 team totals / 446 1st period total ONLY in leagues that euhockey_calib does not
    cover (longshot.py HK_LG): ECHL, MHL, Belarus, Alps, France, UK, Poland, Kazakhstan, Latvia, Erste Liga, women...
  * rugby union: 18/19/20 totals, 68/69/70 1st-half totals, 16 handicap, 66 1st-half handicap, 10 double chance, 1 1X2.
  * baseball: 251 winner, 258 total, 256 handicap (all incl. extra innings).
Handicap / double chance / 1X2 / winner legs are NEVER taken (NO_EDGE below): they pass on all games, but where our
model is above the price they win only about the price's own chance (price-conditioned test).
Rules: band must pass (Tier 1 >= 82% from its threshold band up, n >= 200 games per band, TEST >= 82%; Tier 2 78%);
the league's own record from that band up caps it (< 100 games -> Tier 2 at most; < 82% -> Tier 2 / none);
price >= 1.20 (<= 1.70); model minus SportyBet's own no-margin chance (outcome "probability") 0..0.15; model <= 0.95.
Team matching is strict: the SportyBet game must match ONE Flashscore fixture of the same competition within 3 hours of
kick-off with both names similar (or, if no fixture, both names clearly and uniquely similar); otherwise skipped.

  python extra_hockey_picks.py [--to YYYY-MM-DD] [--debug]   -> reports/extra_picks_hockeyplus_{today}.json
  python extra_hockey_picks.py --sport rugby --to 2026-12-28 --no-save --debug     (preview later games, writes nothing)
"""
from __future__ import annotations

import argparse, collections, datetime as dt, difflib, json, re, sqlite3, time, unicodedata
from pathlib import Path

from book_favs import http, sporty_all, LAGOS
import hockeyplus_backtest as HB

HERE = Path(__file__).resolve().parent
CAL = json.loads((HERE / "reports" / "hockeyplus_calib.json").read_text())

# SportyBet tournament -> Flashscore competition (verified by name; only competitions with history)
COMP = {
    "ice-hockey": {
        "USA - AHL": "/hockey/usa/ahl/", "USA - ECHL": "/hockey/usa/echl/", "Russia - MHL": "/hockey/russia/mhl/",
        "Russia - VHL": "/hockey/russia/vhl/", "Russia - KHL": "/hockey/russia/khl/", "Canada - OHL": "/hockey/canada/ohl/",
        "Finland - Liiga": "/hockey/finland/liiga/", "Czechia - Extraliga": "/hockey/czech-republic/extraliga/",
        "Germany - DEL": "/hockey/germany/del/", "Germany - DEL 2": "/hockey/germany/del2/",
        "Belarus - Extraliga": "/hockey/belarus/extraleague/", "Austria - ICE Hockey League": "/hockey/austria/ice-hockey-league/",
        "Slovakia - Extraliga": "/hockey/slovakia/tipsport-liga/", "International - Alps Hockey League": "/hockey/europe/alps-hockey-league/",
        "France - Ligue Magnus": "/hockey/france/ligue-magnus/", "Kazakhstan - Pro Hockey League": "/hockey/kazakhstan/championship/",
        "England - Elite League": "/hockey/united-kingdom/elite-league/", "Switzerland - Swiss League": "/hockey/switzerland/swiss-league/",
        "Denmark - Superisligaen": "/hockey/denmark/metal-ligaen/", "Denmark - Metal Ligaen": "/hockey/denmark/metal-ligaen/",
        "International - Erste Liga": "/hockey/hungary/erste-liga/", "Poland - Polska Hokej Liga": "/hockey/poland/polish-hockey-league/",
        "Latvia - Latvian Hockey League": "/hockey/latvia/optibet-hokeja-liga/", "Sweden - U20 Nationell": "/hockey/sweden/superelit-u20/",
        "USA - PWHL, Women": "/hockey/usa/pwhl-women/", "Sweden - SDHL": "/hockey/sweden/sdhl-women/",
        "Russia - WHL, Women": "/hockey/russia/whl-women/", "Finland - Auroraliiga": "/hockey/finland/auroraliiga-women/"},
    "rugby": {
        "Rugby Union - Top 14": "/rugby-union/france/top-14/", "Rugby Union - United Rugby Championship": "/rugby-union/world/united-rugby-championship/",
        "Rugby Union - RFU Championship": "/rugby-union/england/championship-rugby/", "Rugby Union - League One, Division 1": "/rugby-union/japan/league-one/",
        "Rugby Union - English Premiership": "/rugby-union/england/premiership-rugby/", "Rugby Union - Super Rugby": "/rugby-union/world/super-rugby/",
        "Rugby Union - Super Rugby Pacific": "/rugby-union/world/super-rugby/",
        "Rugby Union - English Premiership, Women": "/rugby-union/england/premiership-women/",
        "Rugby Union - European Rugby Champions Cup": "/rugby-union/europe/european-rugby-champions-cup/",
        "Rugby Union - Champions Cup": "/rugby-union/europe/european-rugby-champions-cup/",
        "Rugby Union - Super Rygbi Cymru": "/rugby-union/wales/super-rygbi-cymru/", "Rugby Union - Six Nations": "/rugby-union/europe/six-nations/"},
    "baseball": {
        "Mexico - Liga Mexicana del Pacifico": "/baseball/mexico/lmp/", "Venezuela - LVBP": "/baseball/venezuela/lvbp/",
        "Dominican Republic - LIDOM": "/baseball/dominican-republic/lidom/", "Australia - ABL": "/baseball/australia/abl/"},
}
SR_SPORT = {"ice-hockey": 4, "rugby": 12, "baseball": 3}
# leagues the existing hockey scan (sports_model.py + longshot.py HK_LG / euhockey_calib) already tiers for 18/19/20/446
HK_LG = {"Russia - KHL", "Russia - VHL", "Germany - DEL", "Germany - DEL 2", "Austria - ICE Hockey League", "Czechia - Extraliga",
         "Finland - Liiga", "Finland - Mestis", "Sweden - SHL", "Sweden - HockeyAllsvenskan", "Switzerland - National League",
         "Switzerland - Swiss League", "Slovakia - Extraliga", "Denmark - Superisligaen", "Denmark - Metal Ligaen",
         "Norway - Eliteserien", "USA - AHL"}
TOTALS = {"18", "19", "20", "446"}
STOP = {"hc", "hk", "ec", "ehc", "ev", "sc", "ik", "if", "fc", "hockey", "club", "rugby", "rc", "the", "de", "les", "team",
        "ice", "jhc", "mhc", "khl", "ks", "gks", "kh", "w", "ehv", "erc", "ihc", "union", "stade", "us", "asm", "rfc", "rufc"}


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return [t for t in re.split(r"[^a-z0-9]+", s) if t and t not in STOP]


def sim(a, b):
    """name similarity 0..1: shared significant tokens (prefix-tolerant, 'dyn.' ~ 'dynamo') or string ratio"""
    A, B = norm(a), norm(b)
    if not A or not B:
        return 0.0
    tok = 0
    for x in A:
        for y in B:
            if x == y or (min(len(x), len(y)) >= 3 and (x.startswith(y) or y.startswith(x))):
                tok = max(tok, 1.0 if min(len(x), len(y)) >= 4 or x == y else 0.7)
    return max(tok, difflib.SequenceMatcher(None, " ".join(A), " ".join(B)).ratio())


def fixtures(con, comp):
    return con.execute("select ts, coalesce(home_id, home), coalesce(away_id, away), home, away from matches where comp=? "
                       "and ts > ?", (comp, time.time() - 3 * 86400)).fetchall()


def match_game(e, fx, names):
    """-> (home id, away id, how) or None. fx = fixtures of the comp; names = {team id: name} of finished games"""
    t0 = e["estimateStartTime"] / 1000
    near = [f for f in fx if abs(f[0] - t0) <= 3 * 3600]
    sc = [(sim(e["homeTeamName"], f[3]), sim(e["awayTeamName"], f[4]), f) for f in near]
    good = [x for x in sc if min(x[0], x[1]) >= 0.5 or (max(x[0], x[1]) >= 0.85 and min(x[0], x[1]) >= 0.3)]
    if len(good) == 1:
        return good[0][2][1], good[0][2][2], f"fixture {good[0][2][3]} v {good[0][2][4]}"
    if good:
        return None
    hits = []
    for side in ("homeTeamName", "awayTeamName"):
        s = sorted(((sim(e[side], n), tid) for tid, n in names.items()), reverse=True)
        if not s or s[0][0] < 0.85 or (len(s) > 1 and s[1][0] >= s[0][0] - 0.1):
            return None
        hits.append(s[0][1])
    return hits[0], hits[1], f"names {names[hits[0]]} v {names[hits[1]]}"


# Markets driven by team STRENGTH (who wins / by how much). The all-games band test passes, but the price-conditioned
# test (hockeyplus_calib.json "price_check": OddsPortal closing 1X2, legs where our model is 0-15 pts above the
# market, as the live rule selects) shows they win only about the MARKET's chance (hockey DC 12 78%, DC 1X 76%,
# rugby AH+ 76.8%), so our form model has no edge there. Never booked.
NO_EDGE = {"ice-hockey": {"double chance 1X", "double chance X2", "double chance 12", "1X2 win (60 min)", "winner incl OT",
                          "AH regular time +", "AH regular time -", "handicap incl OT +", "handicap incl OT -"},
           "rugby": {"AH +", "AH -", "1H AH +", "1H AH -", "double chance (home or draw / away or draw)", "1X2 win"},
           "baseball": {"winner", "AH +", "AH -"}}


def threshold_tier(sport, grp, comp, b):
    """tier, est for a leg in band b of group grp in league comp (None if not validated)"""
    R = CAL[sport]
    v = R["verdict"].get(grp) or {}
    C = R["calib"]["*"].get(grp, {}).get("all", {})
    w, n, g = C.get(b, [0, 0, 0])
    if g < 200 or not v:
        return None, None
    est = w / n
    tier = None
    for t in ("1", "2"):
        if t in v and HB.BANDS.index(v[t]["from"]) <= HB.BANDS.index(b) <= HB.BANDS.index(v[t]["to"]):
            tier = int(t)
            break
    if tier is None:
        return None, est
    L = (R["calib"].get(comp) or {}).get(grp, {}).get("all", {})
    up = HB.BANDS[HB.BANDS.index(v[str(tier)]["from"]):HB.BANDS.index(v[str(tier)]["to"]) + 1]
    lw, ln, lg = (sum(L.get(x, [0, 0, 0])[k] for x in up) for k in range(3))
    lrate = lw / ln if ln else 0
    if lg < 100:
        tier = 2  # league has too few games in these bands: never Tier 1 on the pooled result alone
    elif lrate < .82:
        tier = 2 if lrate >= .78 else None
    if tier == 2 and est < .78:
        tier = None
    return tier, min(est, lrate) if lg >= 100 else est


def outcome_key(sport, mid, spec, desc):
    """SportyBet market/outcome -> backtest key, or None"""
    spec = spec or ""
    m = re.match(r"(Over|Under) ([\d.]+)", desc or "")
    if mid in ("18", "19", "20", "446", "412", "68", "69", "70", "258") and m and spec.startswith("total="):
        return f"{mid}|{m.group(1)}|{float(m.group(2))}"
    hc = re.match(r"hcp=(-?[\d.]+)$", spec)
    if mid in ("16", "410", "66", "256") and hc:
        hx = float(hc.group(1))
        if desc.startswith("Home"):
            return f"{mid}|Home|{hx}"
        if desc.startswith("Away"):
            return f"{mid}|Away|{-hx}"
    eh = re.match(r"hcp=(\d+):(\d+)$", spec)
    if mid == "14" and eh:
        a, b = int(eh.group(1)), int(eh.group(2))
        ah = "16"
        if desc.startswith("Home"):
            return f"{ah}|Home|{a - b - 0.5}"
        if desc.startswith("Away"):
            return f"{ah}|Away|{b - a - 0.5}"
    if mid == "10":
        return {"Home or Draw": "10|1X", "Draw or Away": "10|X2", "Home or Away": "10|12"}.get(desc)
    if mid in ("1", "406", "251") and desc in ("Home", "Away"):
        return f"{mid}|{desc}"
    if mid == "29" and desc in ("Yes", "No"):
        return f"29|{desc}"
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--to", default=str(dt.date.today() + dt.timedelta(days=1)))
    ap.add_argument("--debug", action="store_true")
    ap.add_argument("--sport", choices=["ice-hockey", "rugby", "baseball"], action="append", help="default: all three")
    ap.add_argument("--no-save", action="store_true", help="print only (e.g. with a later --to, to preview)")
    a = ap.parse_args()
    con = sqlite3.connect(f"file:{HB.DB.as_posix()}?mode=ro", uri=True)
    end = dt.datetime.combine(dt.date.fromisoformat(a.to), dt.time(23, 59), LAGOS).timestamp()
    now = time.time() + 30 * 60
    legs, skipped, near_miss = [], collections.Counter(), []
    for sport in a.sport or ("ice-hockey", "rugby", "baseball"):
        if sport not in CAL:
            print(f"{sport}: no backtest in hockeyplus_calib.json"); continue
        R = CAL[sport]; model = R["model"]
        games, _ = HB.load(sport)
        st = HB.State(sport)
        for g in games:
            st.add(g)
        evs = [e for e in sporty_all(SR_SPORT[sport], "1" if sport != "baseball" else "251")
               if now <= e.get("estimateStartTime", 0) / 1000 <= end]
        print(f"\n== {sport}: {len(evs)} SportyBet games now..{a.to}")
        fxc = {}
        for e in evs:
            tour = e["_tour"]
            comp = COMP[sport].get(tour)
            if not comp:
                skipped[f"{sport}: competition without history ({tour})"] += 1; continue
            if comp not in fxc:
                fxc[comp] = fixtures(con, comp)
            names = {tid: st.name[tid] for (c, tid) in st.hist if c == comp and tid in st.name}
            mg = match_game(e, fxc[comp], names)
            if not mg:
                skipped[f"{sport}: teams not matched"] += 1
                print(f"   no team match: {tour} | {e['homeTeamName']} v {e['awayTeamName']}"); continue
            hid, aid, how = mg
            f = st.feats(comp, hid, aid)
            if not f:
                skipped[f"{sport}: < 6 previous games in this competition"] += 1; continue
            if a.debug:
                print(f"   {tour[:28]:28} {e['homeTeamName']} v {e['awayTeamName']}  <- {how}")
            P = HB.probs(sport, model, comp, f, fine=True)
            d = {}
            for i in range(3):
                try:
                    d = http(f"https://www.sportybet.com/api/ng/factsCenter/event?eventId={e['eventId']}&productId=3").get("data") or {}
                except Exception:
                    d = {}
                if d.get("markets"):
                    break
                time.sleep(2 + 2 * i)
            for m in d.get("markets") or []:
                mid = str(m.get("id"))
                if sport == "ice-hockey" and mid in TOTALS and tour in HK_LG:
                    continue  # existing hockey scan covers it
                for o in m.get("outcomes") or []:
                    if not (o.get("odds") and o.get("probability") and o.get("isActive", 1)):
                        continue
                    key = outcome_key(sport, mid, m.get("specifier"), o.get("desc"))
                    if not key or key not in P:
                        continue
                    grp, p = P[key]
                    price, pb = float(o["odds"]), float(o["probability"])
                    b = HB.band(p)
                    if not b:
                        continue
                    tier, est = threshold_tier(sport, grp, comp, b)
                    row = {"ko": dt.datetime.fromtimestamp(e["estimateStartTime"] / 1000, LAGOS).strftime("%Y-%m-%d %H:%M"),
                           "lg": tour, "game": f"{e['homeTeamName']} v {e['awayTeamName']}",
                           "market": m.get("desc") or mid, "pick": o.get("desc"), "price": price, "book": round(pb, 4),
                           "model": round(p, 4), "est": round(est, 4) if est else est, "tier": tier,
                           "type": f"{'hockey' if sport == 'ice-hockey' else sport} {tour.split(' - ', 1)[-1]} {grp}",
                           "sport": "hockey" if sport == "ice-hockey" else sport, "eventId": e["eventId"], "marketId": mid,
                           "specifier": m.get("specifier") or "", "outcomeId": o["id"]}
                    why = None
                    if grp in NO_EDGE[sport]:
                        why = "strength market: no edge over the price (price check)"
                        tier = None
                    elif not tier:
                        why = "band not validated / league weak"
                    elif not (1.20 <= price <= 1.70):
                        why = "price outside 1.20-1.70"
                    elif not (0 <= p - pb <= 0.15):
                        why = "model more than 15 pts above SportyBet" if p > pb else "model below SportyBet"
                    if why:
                        skipped[why] += 1
                        if tier and price >= 1.15:
                            near_miss.append((why, row))
                        continue
                    legs.append(row)
            time.sleep(0.3)
    legs.sort(key=lambda r: (r["tier"], -r["est"]))
    print(f"\n{len(legs)} legs | Tier 1: {sum(r['tier'] == 1 for r in legs)} | Tier 2: {sum(r['tier'] == 2 for r in legs)}")
    print("skipped:", dict(skipped))
    for r in legs:
        print(f"  T{r['tier']} {r['ko'][5:]} {r['lg'][:26]:26} {r['game'][:40]:40} | {r['market'][:30]:30} {r['pick']:16} @{r['price']:.2f} "
              f"| model {r['model']:.0%} SportyBet {r['book']:.0%} | backtest {r['est']:.1%}")
    if a.debug:
        print("\nnear misses (validated band, failed price or gap rule):")
        for why, r in sorted(near_miss, key=lambda x: -x[1]["model"])[:40]:
            print(f"  {why:38} {r['game'][:34]:34} {r['market'][:26]:26} {r['pick']:16} @{r['price']:.2f} model {r['model']:.0%} SB {r['book']:.0%} T{r['tier']}")
    if a.no_save:
        return
    out = HERE / "reports" / f"extra_picks_hockeyplus_{dt.date.today()}.json"
    out.write_text(json.dumps(legs, indent=1))
    print("->", out)


if __name__ == "__main__":
    main()
