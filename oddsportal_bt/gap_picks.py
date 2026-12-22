"""Live picks for the football markets that PASSED gaps_backtest.py (see tracking/TESTED_MARKETS.md).

Goal markets (Double Chance, AH +1.5, Win Either Half, Win to Nil No, Team to Score in Both Halves No,
2nd-half goals, Multigoals): chance from SportyBet's OWN 1X2 + Over/Under 2.5 prices through the same market-implied
Poisson the backtest used (gaps_backtest.solve_lams, 1st-half share 0.447 / 0.445).
Stat markets (Shots on Target 1X2 home, Corners 1X2 home, Booking Points O/U, Match Cards 2nd Half N+): form model
(reports/gaps_model.json, fitted on FootyStats train seasons), features from Sportradar (last 10 matches).
NOT wired: total shots (SportyBet counts blocked shots, our backtest data did not), early-goal windows (SportyBet's
"Early Goals" market is not the market we tested).

Tier = real win rate in the leg's model band (min of football-data and FootyStats where both exist), capped by the
league's own 80%+ record; leagues outside the 22 backtested ones are capped at Tier 2.
A leg is kept only if price >= 1.20 and our chance is 0-15 points above SportyBet's own de-vigged chance (as fb_stats_picks).

  python gap_picks.py [--to YYYY-MM-DD]   -> reports/gap_picks_{today}.json  (read by longshot.py)
"""
import argparse, collections, datetime as dt, json, math, statistics as S, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

import gaps_backtest as G
from book_favs import http
from fb_stats_picks import sr, sporty_events, SKIP, LAGOS

HERE = Path(__file__).parent
CAL = json.load(open(HERE / "reports" / "gaps_calib.json"))
RULES = json.load(open(HERE / "reports" / "gaps_t1_rules.json"))
SM = json.load(open(HERE / "reports" / "gaps_model.json"))
FS_LG = {"England - Championship": "england-championship", "England - Premier League": "england-premier-league",
         "Italy - Serie B": "italy-serie-b", "Italy - Serie A": "italy-serie-a", "Spain - LaLiga 2": "spain-segunda-division",
         "Spain - LaLiga": "spain-la-liga", "Netherlands - Eredivisie": "netherlands-eredivisie", "Germany - Bundesliga": "germany-bundesliga",
         "Germany - 2. Bundesliga": "germany-2-bundesliga", "Turkiye - Super Lig": "turkey-super-lig", "Portugal - Liga Portugal": "portugal-liga-nos",
         "Greece - Super League": "greece-super-league", "Romania - Superliga": "romania-liga-i", "Switzerland - Super League": "switzerland-super-league",
         "Scotland - Premiership": "scotland-premiership", "Japan - J1 League": "japan-j1-league", "Belgium - Pro League": "belgium-pro-league",
         "Norway - Eliteserien": "norway-eliteserien", "France - Ligue 1": "france-ligue-1", "Czechia - 1. Liga": "czech-republic-first-league",
         "Poland - Ekstraklasa": "poland-ekstraklasa", "Denmark - Superliga": "denmark-superliga"}
SH, SA = 0.447, 0.445  # share of goals scored in the 1st half (train seasons)

# SportyBet (marketId, specifier or None, outcome desc) -> backtest event name
GOAL_MK = {("10", None, "Home or Draw"): "DC 1X", ("10", None, "Draw or Away"): "DC X2", ("10", None, "Home or Away"): "DC 12",
           ("16", "hcp=1.5", "Home (+1.5)"): "AH home +1.5", ("16", "hcp=-1.5", "Away (+1.5)"): "AH away +1.5",
           ("50", None, "Yes"): "home win either half", ("51", None, "Yes"): "away win either half",
           ("33", None, "No"): "home win to nil No", ("34", None, "No"): "away win to nil No",
           ("56", None, "No"): "home score both halves No", ("57", None, "No"): "away score both halves No",
           ("90", "total=0.5", "Over 0.5"): "2H match Over 0.5", ("90", "total=2.5", "Under 2.5"): "2H match Under 2.5",
           ("91", "total=1.5", "Under 1.5"): "2H home Under 1.5", ("91", "total=2.5", "Under 2.5"): "2H home Under 2.5",
           ("92", "total=1.5", "Under 1.5"): "2H away Under 1.5", ("92", "total=2.5", "Under 2.5"): "2H away Under 2.5",
           ("548", None, "1-5"): "multigoals 1-5", ("548", None, "1-6"): "multigoals 1-6"}
EV_IX = {k: i for i, k in enumerate(G.EV_NAMES)}


MINP = float(next((__import__("sys").argv[i + 1] for i, a in enumerate(__import__("sys").argv) if a == "--min-price"), 1.20))  # price floor (user may waive it)


def band(p):
    return "0.90+" if p >= .90 else f"{math.floor(p * 20) / 20:.2f}"


def est_of(srcs, ev, p, lg):
    """real win rate for event `ev` at model chance p, from the backtest sources (min over sources),
    capped by the league row; None if the type is not Tier-1/2 material at this chance."""
    rates = []
    for s in srcs:
        w, n = CAL.get(f"{s} | {ev}", {}).get(band(p), [0, 0])
        if n >= 200:
            rates.append(w / n)
    if not rates:
        return None, None
    est = min(rates)
    slug = FS_LG.get(lg)
    if slug:
        lw, ln = CAL.get(f"{srcs[-1]} @ {slug} | {ev}", {}).get("0.80+", [0, 0])
        if p >= .80 and ln >= 150:
            est = min(est, lw / ln)
    tier = 1 if est >= .82 else 2 if est >= .78 else None
    if tier == 1 and not slug:
        tier = 2  # league never backtested
    return tier, est


def devig(m):
    oc = [o for o in m.get("outcomes") or [] if o.get("odds") and o.get("isActive", 1)]
    s = sum(1 / float(o["odds"]) for o in oc)
    if str(m.get("id")) in ("10", "63", "85"):  # double chance: the three outcomes overlap and cover 200%
        s /= 2
    return {o["desc"]: (1 / float(o["odds"])) / s for o in oc} if s else {}


def find(mk, mid, spec=None):
    return next((m for m in mk if str(m.get("id")) == mid and (spec is None or (m.get("specifier") or "") == spec)), None)


def goal_legs(e, mk, lg):
    m1, mo = find(mk, "1"), find(mk, "18", "total=2.5")
    if not m1 or not mo:
        return []
    f1, fo = devig(m1), devig(mo)
    if not {"Home", "Away"} <= set(f1) or "Over 2.5" not in fo:
        return []
    lam = G.solve_lams(np.array([[f1["Home"], f1["Away"], fo["Over 2.5"]]]))[0]
    P = [G.pmf([lam[0] * SH], G._K), G.pmf([lam[1] * SA], G._K), G.pmf([lam[0] * (1 - SH)], G._K), G.pmf([lam[1] * (1 - SA)], G._K)]
    J = np.einsum("na,nb,nc,nd->nabcd", *P).reshape(1, -1).astype(np.float32)
    PR = (J @ G.EV_MAT)[0]
    out = []
    for m in mk:
        mid, spec = str(m.get("id")), m.get("specifier") or None
        fair = None
        for o in m.get("outcomes") or []:
            ev = GOAL_MK.get((mid, spec, o.get("desc"))) or GOAL_MK.get((mid, None, o.get("desc")))
            if not ev or not o.get("odds") or not o.get("isActive", 1):
                continue
            p, price = float(PR[EV_IX[ev]]), float(o["odds"])
            fair = fair or devig(m)
            tier, est = est_of(["football[fd]", "football[fs]"], ev, p, lg)
            if tier and price >= MINP and 0 <= p - fair.get(o["desc"], 1) <= 0.15:
                out.append({"market": m.get("desc") or mid, "pick": o["desc"], "price": price, "model": p, "book": fair.get(o["desc"]),
                            "marketId": mid, "specifier": m.get("specifier") or "", "outcomeId": o["id"], "type": f"football {ev}",
                            "est": est, "tier": tier})
    return out


# ------------------------------------------------------------------ stat legs (form model, Sportradar features)
def team_rows(uid):
    d = sr(f"stats_team_lastx/{uid}/10", 6 * 3600)
    rows = []
    for m in ((d or {}).get("data") or {}).get("matches") or []:
        res = m.get("result") or {}
        if res.get("home") is None or m.get("canceled") or m.get("postponed"):
            continue
        home = m["teams"]["home"].get("uid") == int(uid)
        v = ((sr(f"match_detailsextended/{m['_id']}", None) or {}).get("data") or {}).get("values") or {}
        st = {"goals": (res["home"], res["away"])}
        if "125" in v:
            st["sot"] = (v["125"]["value"]["home"], v["125"]["value"]["away"])
        if "124" in v:
            st["corners"] = (v["124"]["value"]["home"], v["124"]["value"]["away"])
        if "40" in v:
            z = {"home": 0, "away": 0}
            y, yr, r = v["40"]["value"], (v.get("45") or {}).get("value") or z, (v.get("50") or {}).get("value") or z
            st["bookpts"] = tuple(10 * int(y[s]) + 35 * int(yr[s]) + 25 * int(r[s]) for s in ("home", "away"))
            per = [(v.get(k) or {}).get("value") for k in ("1627", "yellowredcardsperiod", "1628")]
            if per[0]:
                try:
                    h2 = lambda x, s: int(str(x[s]).split("/")[1]) if x else 0
                    st["cards2H"] = tuple(sum(h2(x, s) for x in per) for s in ("home", "away"))
                except Exception:
                    pass
        rows.append({k: (a, b) if home else (b, a) for k, (a, b) in st.items()})
    return rows


def form_mu(H, A, s):
    def avg(R, k):
        x = [r[s][k] for r in R if s in r]
        return S.mean(x) if len(x) >= 5 else None
    v = [avg(H, 0), avg(H, 1), avg(A, 0), avg(A, 1)]
    if None in v or s not in SM:
        return None
    sg = S.mean(r["goals"][0] - r["goals"][1] for r in H) - S.mean(r["goals"][0] - r["goals"][1] for r in A)
    bh, ba = SM[s]["home"]["b"], SM[s]["away"]["b"]
    mh = max(0.05, bh[0] + bh[1] * v[0] + bh[2] * v[3] + bh[3] * sg)
    ma = max(0.05, ba[0] + ba[1] * v[2] + ba[2] * v[1] + ba[3] * (-sg))
    return mh, ma, SM[s]["home"]["sd"], SM[s]["away"]["sd"]


Phi = lambda x: 0.5 * (1 + math.erf(x / math.sqrt(2)))


def stat_legs(e, mk, lg, H, A):
    out = []

    def add(m, o, ev, p):
        tier, est = est_of(["football[fs-stats]"], ev, p, lg)
        fair = devig(m).get(o["desc"], 1)
        price = float(o["odds"])
        if tier and price >= MINP and 0 <= p - fair <= 0.15:  # a bigger gap = our model is more likely wrong than SportyBet
            out.append({"market": m.get("desc"), "pick": o["desc"], "price": price, "model": p, "book": fair, "marketId": str(m["id"]),
                        "specifier": m.get("specifier") or "", "outcomeId": o["id"], "type": f"football {ev}", "est": est, "tier": tier})

    for mid, s, ev in (("900318", "sot", "most sot 1X2 home"), ("162", "corners", "most corners 1X2 home")):
        m, f = find(mk, mid), form_mu(H, A, s)
        if m and f:
            mh, ma, sh, sa = f
            o = next((o for o in m["outcomes"] if o["desc"] == "Home" and o.get("odds")), None)
            if o:
                add(m, o, ev, 1 - Phi((0.5 - (mh - ma)) / math.hypot(sh, sa)))
    f = form_mu(H, A, "bookpts")
    for m in (x for x in mk if str(x.get("id")) == "138") if f else ():
        L = float((m.get("specifier") or "total=0").split("=")[1])
        po = 1 - Phi((L - f[0] - f[1]) / math.hypot(f[2], f[3]))
        for o in m["outcomes"]:
            if o.get("odds"):
                add(m, o, f"bookpts match {o['desc'].split()[0]}", po if o["desc"].startswith("Over") else 1 - po)
    f, m = form_mu(H, A, "cards2H"), find(mk, "800065")
    if f and m:
        for o in m["outcomes"]:
            try:
                L = int(o["desc"].rstrip("+")) - 0.5
            except ValueError:
                continue
            if o.get("odds"):
                add(m, o, "cards2H match Over", 1 - Phi((L - f[0] - f[1]) / math.hypot(f[2], f[3])))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--to", default=str(dt.date.today() + dt.timedelta(days=3))); ap.add_argument("--min-price", type=float, default=1.20)
    a = ap.parse_args()
    end = dt.datetime.combine(dt.date.fromisoformat(a.to), dt.time(23, 59)).timestamp()
    now = time.time() + 30 * 60
    evs = [e for e in sporty_events() if now <= e.get("estimateStartTime", 0) / 1000 <= end and not SKIP.search(e.get("_tour", ""))]
    print(f"{len(evs)} SportyBet football games now..{a.to}")

    def detail(e):
        for i in range(4):
            try:
                d = http(f"https://www.sportybet.com/api/ng/factsCenter/event?eventId={e['eventId']}&productId=3").get("data") or {}
            except Exception:
                d = {}
            if d.get("markets"):
                return e, d["markets"]
            time.sleep(3 + 2 * i)
        return e, []

    with ThreadPoolExecutor(6) as ex:
        det = [x for x in ex.map(detail, evs) if x[1]]
    stat_games = [(e, mk) for e, mk in det if any(str(m.get("id")) in ("900318", "162", "138", "800065") for m in mk)]
    uids = {e[k].split(":")[-1] for e, _ in stat_games for k in ("homeTeamId", "awayTeamId") if e.get(k)}
    with ThreadPoolExecutor(8) as ex:
        hist = dict(zip(uids, ex.map(team_rows, uids)))
    print(f"{len(det)} with markets, {len(stat_games)} with stat markets; {len(uids)} team histories")
    best = {}
    for e, mk in det:
        lg = e.get("_tour", "")
        legs = goal_legs(e, mk, lg)
        H, A = (hist.get((e.get(k) or "").split(":")[-1]) or [] for k in ("homeTeamId", "awayTeamId"))
        if len(H) >= 6 and len(A) >= 6:
            legs += stat_legs(e, mk, lg, H, A)
        for r in legs:  # one leg per game: highest real win rate, then highest price
            r.update({"ko": dt.datetime.fromtimestamp(e["estimateStartTime"] / 1000, LAGOS).strftime("%Y-%m-%d %H:%M"), "lg": lg,
                      "game": f"{e['homeTeamName']} v {e['awayTeamName']}", "eventId": e["eventId"], "sport": "football", "now": r["price"]})
            k = (r["tier"], -r["est"] if r["tier"] == 1 else 0, -math.log(r["est"]) / math.log(r["price"]))
            if e["eventId"] not in best or k < best[e["eventId"]][0]:
                best[e["eventId"]] = (k, r)
    legs = sorted((r for _, r in best.values()), key=lambda r: (r["tier"], r["ko"]))
    print(f"{len(legs)} games with a qualifying leg: tier 1 = {sum(r['tier'] == 1 for r in legs)}, "
          f"by type {dict(collections.Counter(r['type'] for r in legs))}\n")
    for r in legs:
        print(f"  T{r['tier']} {r['ko'][5:]} {r['game'][:38]:<38} {r['lg'][:24]:<24} | {r['market'][:30]:<30} {r['pick']:<12} @{r['price']:.2f} "
              f"| model {r['model']:.0%} book {r['book']:.0%} real {r['est']:.0%}")
    (HERE / "reports" / f"gap_picks_{dt.date.today()}.json").write_text(json.dumps(legs, indent=1))


if __name__ == "__main__":
    main()
