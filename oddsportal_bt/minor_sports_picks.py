"""Live legs for TABLE TENNIS, SNOOKER and FUTSAL, scored with the SAME models as minor_sports_backtest.py and tiered
ONLY from its results (reports/minor_sports_calib.json). Run minor_sports_backtest.py first after new data.

A leg qualifies only if
  - its market's band passed in the backtest (Tier 1: every non-empty band from the threshold up >= 82% with n >= 200
    and TEST >= 82% with n >= 100; Tier 2 the same with 78%) and the leg's own band has n >= 200,
  - price >= 1.20, and our chance minus SportyBet's own (the outcome's `probability`, its no-margin chance) is 0-0.15.

Identity (strict, never guessed):
  snooker  SportyBet "Last, First" -> the Flashscore player whose full-name slug has exactly the same name words
           (Flashscore WU/WV field), else the ONE player whose slug contains all of them ("Vafaei, Hossein" ->
           vafaei-ayouri-hossein), among players seen since 2024; doubles pairs excluded. Zero or 2+ hits -> skipped. Match format (first to
           N) from SportyBet's correct-score variant "bestof:K"; unknown -> skipped.
  futsal   only the 5 backtested leagues (Russia Superliga, Spain Liga Prime, Japan F. League, Portugal 1a Divisao,
           Czechia 1st Liga); team names matched inside that league only (normalised name ratio >= 0.85 and clear of
           the runner-up by 0.10). Other leagues (e.g. Hungary NB I) have no ratings -> skipped.
  table t. Flashscore stopped carrying Setka Cup / TT Cup / Liga Pro on 9 Jun 2024, so there are NO current player
           ratings. 1st-game markets use SportyBet's own no-margin winner chance as the input instead of our Elo; that
           input was not the one backtested, so these legs are capped at Tier 2. Winner legs are never picked (the
           model would be SportyBet's own number).

  python minor_sports_picks.py [--debug] [--min-price 1.20]
      -> reports/extra_picks_minor_{today}.json  (list of legs; today = Lagos date)
"""
import argparse, collections, datetime as dt, difflib, json, re, sqlite3, time, unicodedata, urllib.parse
from pathlib import Path

from book_favs import http, sporty_all, LAGOS
from minor_sports_backtest import (DB, BANDS, band, race, sn_clean, sn_ratings, fu_clean, fu_run, fu_probs, slugs)

HERE = Path(__file__).resolve().parent
CAL = json.load(open(HERE / "reports" / "minor_sports_calib.json"))
C, PAR = CAL["calib"], CAL["params"]
SID = {"table-tennis": 20, "snooker": 19, "futsal": 29}
FUTSAL_LG = {"Russia - Superliga": "/futsal/russia/superliga/", "Spain - Liga Prime": "/futsal/spain/liga-nacional/",
             "Japan - F. League": "/futsal/japan/f-league/", "Portugal - 1a Divisao": "/futsal/portugal/liga-placard/",
             "Czechia - 1st Liga": "/futsal/czech-republic/1-futsal-liga/"}


def plain(s):
    return re.sub(r"[^a-z0-9 ]", " ", unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower())


def threshold(market, need):
    A, T = C.get(market, {}), C.get(market + " TEST", {})
    for i, b in enumerate(BANDS):
        up = [x for x in BANDS[i:] if A.get(x, [0, 0])[1] > 0]
        if not up or up[0] != b:
            continue
        if all(A[x][1] >= 200 and A[x][0] / A[x][1] >= need for x in up):
            tw, tn = sum(T.get(x, [0, 0])[0] for x in up), sum(T.get(x, [0, 0])[1] for x in up)
            if tn >= 100 and tw / tn >= need:
                return b
    return None


def tier(market, p, cap=1):
    b = band(p)
    if b is None:
        return None, None
    w, n = C.get(market, {}).get(b, [0, 0])
    if n < 200:
        return None, None
    est = w / n
    for t, need in ((1, .82), (2, .78)):
        th = threshold(market, need)
        if th and BANDS.index(b) >= BANDS.index(th) and t >= cap:
            return t, est
    return None, est


# ------------------------------------------------------------------------------------------------ states
def snooker_state():
    data, _ = sn_clean()
    _, R, M = sn_ratings(data, PAR["snooker"]["K"])
    names = collections.defaultdict(set)   # frozenset(name words) -> player ids
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    for hid, aid, raw in c.execute("select home_id, away_id, raw from matches where sport='snooker' and ts > 1704067200"):
        for pid, sl in zip((hid, aid), slugs(raw)):
            if sl and pid and "/" not in pid:   # "id1/id2" = doubles pair, not a player
                names[frozenset(sl.split("-"))].add(pid)
    return R, M, names


def find_player(names, nm):
    """exact name-word match, else the unique player whose slug contains every SportyBet name word"""
    w = frozenset(plain(nm).split())
    hit = names.get(w, set())
    if not hit:
        hit = set().union(*[v for k, v in names.items() if w < k]) if any(w < k for k in names) else set()
    return next(iter(hit)) if len(hit) == 1 else None


def futsal_state():
    data, _ = fu_clean()
    _, S = fu_run(data, PAR["futsal"]["decay"])
    teams = collections.defaultdict(dict)   # comp -> {team id: name}
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    for comp, hid, aid, h, a in c.execute("select comp, home_id, away_id, home, away from matches where sport='futsal' "
                                          "and ts > ? order by ts", (time.time() - 400 * 86400,)):
        teams[comp][hid] = h; teams[comp][aid] = a
    return S, teams


STOP = {"fc", "sc", "mfk", "fk", "cf", "fs", "futsal", "club", "ad", "cd", "sl", "sk", "ud", "gd", "afc"}


def tnorm(s):
    return " ".join(w for w in plain(s).split() if w not in STOP)


def match_team(name, cands):
    sc = sorted(((difflib.SequenceMatcher(None, tnorm(name), tnorm(v)).ratio(), k) for k, v in cands.items()), reverse=True)
    if sc and sc[0][0] >= 0.85 and (len(sc) == 1 or sc[1][0] < sc[0][0] - 0.10):
        return sc[0][1]
    return None


# ------------------------------------------------------------------------------------------------ main
def outcomes(d):
    for m in d.get("markets") or []:
        for o in m.get("outcomes") or []:
            if o.get("odds") and o.get("probability") and o.get("isActive", 1):
                yield m, o, float(o["odds"]), float(o["probability"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--debug", action="store_true")
    ap.add_argument("--days", type=int, default=2, help="days ahead incl. today")
    ap.add_argument("--min-price", type=float, default=1.20, help="user rule: 1.20; lower only to inspect")
    a = ap.parse_args()
    now_l = dt.datetime.now(LAGOS)
    end = dt.datetime.combine(now_l.date() + dt.timedelta(days=a.days - 1), dt.time(23, 59), LAGOS).timestamp()
    start = time.time() + 30 * 60
    SN, FU = snooker_state(), futsal_state()
    legs, skipped, seen = [], collections.Counter(), collections.Counter()

    def consider(e, sport, m, o, price, pb, p, market, typ, cap=1):
        if a.debug:
            print(f"    DBG {sport:12} {e['homeTeamName'][:18]:18} v {e['awayTeamName'][:18]:18} {market:28} {o.get('desc', '')[:14]:14}"
                  f" @{price:.2f} model {p:.0%} SportyBet {pb:.0%}")
        if price < a.min_price:
            skipped["price below 1.20"] += 1; return
        if p < 0.70:
            skipped["model below 70%"] += 1; return
        if not (0 <= p - pb <= 0.15):
            skipped["model more than 15 pts above SportyBet" if p > pb else "model below SportyBet"] += 1; return
        tr, est = tier(market, p, cap)
        if not tr:
            skipped["band not validated"] += 1; return
        legs.append({"ko": dt.datetime.fromtimestamp(e["estimateStartTime"] / 1000, LAGOS).strftime("%Y-%m-%d %H:%M"),
                     "lg": e["_tour"], "game": f"{e['homeTeamName']} v {e['awayTeamName']}", "market": m.get("desc"),
                     "pick": o.get("desc"), "price": price, "book": pb, "model": round(p, 4), "est": round(est, 4),
                     "tier": tr, "type": typ, "sport": sport, "eventId": e["eventId"], "marketId": str(m["id"]),
                     "specifier": m.get("specifier") or "", "outcomeId": str(o["id"])})

    for sport, sid in SID.items():
        evs = [e for e in sporty_all(sid) if start <= e.get("estimateStartTime", 0) / 1000 <= end]
        seen[sport] = len(evs)
        print(f"{sport}: {len(evs)} SportyBet events now..tomorrow")
        for e in evs:
            if sport == "futsal" and e["_tour"] not in FUTSAL_LG:
                skipped["futsal league not backtested"] += 1; continue
            if sport == "snooker":
                R, M, names = SN
                ids = []
                for nm in (e["homeTeamName"], e["awayTeamName"]):
                    ids.append(find_player(names, nm))
                if None in ids:
                    skipped["snooker player not matched (none or ambiguous)"] += 1; continue
                if M[ids[0]] < PAR["snooker"]["min_prior_matches"] or M[ids[1]] < PAR["snooker"]["min_prior_matches"]:
                    skipped["snooker: too little history"] += 1; continue
            if sport == "futsal":
                S, teams = FU
                cands = teams.get(FUTSAL_LG[e["_tour"]], {})
                h, aw = match_team(e["homeTeamName"], cands), match_team(e["awayTeamName"], cands)
                if not h or not aw or h == aw:
                    skipped["futsal team not matched"] += 1; continue
                if S.n[h] < PAR["futsal"]["min_prior_matches"] or S.n[aw] < PAR["futsal"]["min_prior_matches"]:
                    skipped["futsal: too little history"] += 1; continue
            try:   # Setka Cup events carry non-numeric ids ("sr:match:Bhv8...|..."), so the id is URL-quoted
                d = http("https://www.sportybet.com/api/ng/factsCenter/event?eventId="
                         f"{urllib.parse.quote(e['eventId'], safe='')}&productId=3").get("data") or {}
            except RuntimeError:
                skipped["event page failed"] += 1; continue
            time.sleep(0.25)
            outs = list(outcomes(d))
            if sport == "snooker":
                bo = {re.search(r"bestof:(\d+)", m.get("specifier") or "").group(1) for m, *_ in outs
                      if str(m["id"]) == "199" and re.search(r"bestof:(\d+)", m.get("specifier") or "")}
                if len(bo) != 1 or int(next(iter(bo))) % 2 == 0:
                    skipped["snooker format unknown / even (draw possible)"] += 1; continue
                N = (int(next(iter(bo))) + 1) // 2
                ef = 1 / (1 + 10 ** ((R[ids[1]] - R[ids[0]]) / 400))
                ph, dist = race(ef, N)
                for m, o, price, pb in outs:
                    if str(m["id"]) == "186" and o.get("desc") in ("Home", "Away"):
                        p = ph if o["desc"] == "Home" else 1 - ph
                        if p >= 0.5:
                            consider(e, sport, m, o, price, pb, p, "snooker winner fav", "snooker winner fav")
                    if str(m["id"]) == "494" and N == 3 and o.get("desc") == "Under 4.5":
                        consider(e, sport, m, o, price, pb, 1 - dist[5], "snooker best-of-5 Under 4.5", "snooker frames Under 4.5")
            elif sport == "futsal":
                lam = S.lam(FUTSAL_LG[e["_tour"]], h, aw)
                if not lam:
                    skipped["futsal: league mean not ready"] += 1; continue
                ph, pd, pa = fu_probs(*lam)
                for m, o, price, pb in outs:
                    if str(m["id"]) == "1" and o.get("desc") in ("Home", "Away"):
                        p = ph if o["desc"] == "Home" else pa
                        if p >= max(ph, pa):
                            consider(e, sport, m, o, price, pb, p, "futsal 1X2 fav (regular time)", "futsal 1X2 fav")
                    if str(m["id"]) == "10" and o.get("desc") in ("Home or Draw", "Draw or Away", "1X", "X2"):
                        homeside = o["desc"] in ("Home or Draw", "1X")
                        if (ph >= pa) == homeside:
                            consider(e, sport, m, o, price, pb, (ph if homeside else pa) + pd, "futsal DC fav or draw",
                                     "futsal double chance fav")
            else:  # table tennis: 1st-game markets only, input = SportyBet's own winner chance, capped at Tier 2
                win = {o.get("desc"): pb for m, o, price, pb in outs if str(m["id"]) == "186"}
                if set(win) != {"Home", "Away"}:
                    skipped["tt: no winner market"] += 1; continue
                pfh = win["Home"] / (win["Home"] + win["Away"])
                fav = "Home" if pfh >= 0.5 else "Away"
                pf = max(pfh, 1 - pfh)
                tb = PAR["table-tennis"]["g1_table"]
                b = min(int((pf - 0.5) / PAR["table-tennis"]["g1_bin"]), len(next(iter(tb.values()))) - 1)
                for m, o, price, pb in outs:
                    spec, desc = m.get("specifier") or "", o.get("desc") or ""
                    if "gamenr=1" not in spec:
                        continue
                    mk = None
                    if str(m["id"]) == "247" and desc in ("Under 19.5", "Over 17.5"):
                        mk = "g1 total " + desc
                    elif str(m["id"]) == "246":
                        g = re.match(r"(Home|Away) \(\+([23])\.5\)", desc)
                        if g:
                            mk = f"g1 {'fav' if g.group(1) == fav else 'dog'} +{g.group(2)}.5"
                    elif str(m["id"]) == "245" and desc == fav:
                        mk = "g1 fav wins"
                    if mk:
                        consider(e, sport, m, o, price, pb, tb[mk][b], "tt " + mk, "table-tennis " + mk, cap=2)
    legs.sort(key=lambda r: (r["tier"], -r["est"]))
    print(f"\n{len(legs)} legs | Tier 1: {sum(r['tier'] == 1 for r in legs)} | Tier 2: {sum(r['tier'] == 2 for r in legs)}"
          f" | events {dict(seen)} | skipped: {dict(skipped)}")
    for r in legs:
        print(f"  T{r['tier']} {r['ko'][5:]} {r['game'][:38]:38} | {r['type']:30} {r['pick']:12} @{r['price']:.2f} | "
              f"model {r['model']:.0%} SportyBet {r['book']:.0%} | backtest {r['est']:.1%} | value {r['est'] * r['price']:.2f}")
    out = HERE / "reports" / f"extra_picks_minor_{now_l.date()}.json"
    out.write_text(json.dumps(legs, indent=1))
    print("wrote", out)


if __name__ == "__main__":
    main()
