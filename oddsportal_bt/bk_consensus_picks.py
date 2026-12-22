"""Basketball Tier 1 favourites from the bookmaker CONSENSUS (not our own model).

Backtest (22 Dec 2026, op_backtest.db, 54,785 basketball games with OddsPortal closing prices, moneyline incl. OT):
de-margined consensus chance (mean over books, >= 3 books) vs real win rate. TEST = games from 1 Jul 2025.
    fair 0.80-0.82  n=1776  won 84.1%  TEST 83.2%
    fair 0.82-0.84  n=1800  won 87.4%  TEST 86.5%
    fair 0.84-0.86  n=1834  won 88.0%  TEST 90.0% (TRAIN 86.4%)
    fair 0.86-0.88  n=1807  won 88.5%  TEST 88.8%
    fair 0.88-0.90  n=1745  won 93.9%  TEST 94.3%
    fair 0.78-0.80  TEST 81.6% -> fails Tier 1
est = the lowest of all/TRAIN/TEST for the band. A leg is booked only if SportyBet's "Winner (incl. OT)" price
>= 1.20 and est x price >= 1.02 (value gate), i.e. SportyBet pays more than the consensus says is fair.
Live consensus = The Odds API h2h (regions eu,uk,us), NBA / NCAAB / Euroleague / NBL only.

    python bk_consensus_picks.py [--to 2026-12-23] [--book]
"""
import argparse, datetime as dt, json, re, statistics
from pathlib import Path

from book_favs import sporty_all, sim, LAGOS
from book_batch import book, price_now
from tier2_favs import odds_api

HERE = Path(__file__).parent
BANDS = [(0.80, 0.82, 0.832), (0.82, 0.84, 0.865), (0.84, 0.86, 0.864), (0.86, 0.88, 0.884), (0.88, 0.90, 0.935)]
LEAGUES = ["basketball_nba", "basketball_ncaab", "basketball_euroleague", "basketball_nbl"]


def apisports_games(evs, have, now, end, max_calls=90):
    """Consensus from API-Basketball (same key as API-Football, free plan 100 calls/day, odds per game).
    Only SportyBet games NOT already covered by The Odds API whose favourite is priced 1.20-1.40 are looked up."""
    import ssl, urllib.request, certifi
    from book_favs import apif_keys
    ctx = ssl.create_default_context(cafile=certifi.where())
    k = apif_keys()[0]

    def g(path):
        r = urllib.request.Request("https://v1.basketball.api-sports.io" + path, headers={"x-apisports-key": k})
        return json.loads(urllib.request.urlopen(r, context=ctx, timeout=30).read())

    def covered(e):
        return any(abs(e["estimateStartTime"] / 1000 - h["ko"].timestamp()) <= 3 * 3600
                   and sim(h["home"], e["homeTeamName"]) + sim(h["away"], e["awayTeamName"]) >= 1.4 for h in have)

    cand = []
    for e in evs:
        ko = dt.datetime.fromtimestamp(e["estimateStartTime"] / 1000, LAGOS)
        m = next((m for m in e.get("markets") or [] if str(m["id"]) == "219"), None)
        if not (now <= ko <= end) or not m or covered(e):
            continue
        ps = [float(o["odds"]) for o in m["outcomes"] if o.get("odds")]
        if ps and 1.20 <= min(ps) <= 1.40:
            cand.append(e)
    days = sorted({dt.datetime.fromtimestamp(e["estimateStartTime"] / 1000, LAGOS).date() for e in cand})
    ag, calls = [], 0
    for d in days:
        ag += g(f"/games?date={d}&timezone=Africa/Lagos")["response"]; calls += 1
    print(f"API-Basketball: {len(cand)} SportyBet games (not on Odds API) with a favourite at 1.20-1.40")
    out = []
    for e in cand:
        ts = e["estimateStartTime"] / 1000
        best = max((x for x in ag if abs(x["timestamp"] - ts) <= 3 * 3600),
                   key=lambda x: sim(x["teams"]["home"]["name"], e["homeTeamName"]) + sim(x["teams"]["away"]["name"], e["awayTeamName"]), default=None)
        if not best or sim(best["teams"]["home"]["name"], e["homeTeamName"]) + sim(best["teams"]["away"]["name"], e["awayTeamName"]) < 1.4:
            print(f"   no API-Basketball match: {e['homeTeamName']} v {e['awayTeamName']} ({e['_tour']})"); continue
        if calls >= max_calls:
            print("   API-Basketball call budget used up"); break
        o = g(f"/odds?game={best['id']}"); calls += 1
        fh = []
        for b in (o["response"][0]["bookmakers"] if o.get("response") else []):
            hw = next((bt for bt in b["bets"] if bt["name"] == "Home/Away"), None)
            v = {x["value"]: float(x["odd"]) for x in (hw or {}).get("values", []) if float(x["odd"]) > 1}
            if "Home" in v and "Away" in v:
                fh.append((1 / v["Home"]) / (1 / v["Home"] + 1 / v["Away"]))
        if len(fh) >= 3:
            out.append({"lg": e["_tour"], "ko": dt.datetime.fromtimestamp(ts, LAGOS), "home": e["homeTeamName"], "away": e["awayTeamName"],
                        "fh": statistics.mean(fh), "nb": len(fh)})
        else:
            print(f"   <3 books: {e['homeTeamName']} v {e['awayTeamName']}")
    print(f"API-Basketball: {len(out)} games with a consensus ({calls} calls used)")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--to", default=str(dt.date.today() + dt.timedelta(days=1)))
    ap.add_argument("--book", action="store_true")
    ap.add_argument("--min-price", type=float, default=1.20)
    a = ap.parse_args()
    key = re.search(r"ODDS_API_KEY\s*=\s*(\S+)", (HERE.parent / ".env").read_text()).group(1).strip("\"'")
    end = dt.datetime.combine(dt.date.fromisoformat(a.to), dt.time(23, 59), LAGOS)
    now = dt.datetime.now(LAGOS) + dt.timedelta(minutes=20)
    games, rem = [], None
    for lk in LEAGUES:
        try:
            gs, rem = odds_api(f"/sports/{lk}/odds/?regions=eu,uk,us&markets=h2h&oddsFormat=decimal", key)
        except Exception as e:
            print("  skip", lk, e); continue
        for g in gs:
            ko = dt.datetime.fromisoformat(g["commence_time"].replace("Z", "+00:00")).astimezone(LAGOS)
            if not now <= ko <= end:
                continue
            fh = []
            for b in g.get("bookmakers") or []:
                m = next((m for m in b["markets"] if m["key"] == "h2h"), None)
                o = {x["name"]: x["price"] for x in (m or {}).get("outcomes", [])}
                if len(o) == 2 and g["home_team"] in o and g["away_team"] in o:
                    x, y = o[g["home_team"]], o[g["away_team"]]
                    fh.append((1 / x) / (1 / x + 1 / y))
            if len(fh) >= 3:
                games.append({"lg": lk, "ko": ko, "home": g["home_team"], "away": g["away_team"], "fh": statistics.mean(fh), "nb": len(fh)})
    print(f"{len(games)} Odds API games in window (credits left {rem})")
    evs = sporty_all(2, "219")
    games += apisports_games(evs, games, now, end)
    legs, seen = [], 0
    for g in games:
        ts = g["ko"].timestamp()
        near = [e for e in evs if abs(e["estimateStartTime"] / 1000 - ts) <= 3 * 3600]
        best = max(near, key=lambda e: sim(g["home"], e["homeTeamName"]) + sim(g["away"], e["awayTeamName"]), default=None)
        if not best or sim(g["home"], best["homeTeamName"]) + sim(g["away"], best["awayTeamName"]) < 1.4:
            continue
        seen += 1
        m = next((m for m in best.get("markets") or [] if str(m["id"]) == "219"), None)
        if not m:
            continue
        for side, fair, oid in (("home", g["fh"], "4"), ("away", 1 - g["fh"], "5")):
            band = next((b for b in BANDS if b[0] <= fair < b[1]), None)
            o = next((o for o in m["outcomes"] if o["id"] == oid), None)
            if not band or not o:
                continue
            p = float(o["odds"])
            team = best["homeTeamName"] if side == "home" else best["awayTeamName"]
            r = {"eventId": best["eventId"], "marketId": "219", "specifier": m.get("specifier") or "", "outcomeId": oid,
                 "sport": "basketball", "type": "basketball winner incl OT", "game": f"{best['homeTeamName']} v {best['awayTeamName']}",
                 "pick": team, "tour": best["_tour"], "ko": g["ko"].strftime("%a %H:%M"), "fair": round(fair, 3),
                 "nb": g["nb"], "est": band[2], "price": p}
            ok = p >= a.min_price and band[2] * p >= 1.02
            print(f"  {'PASS' if ok else 'no  '} {r['ko']} {r['game'][:45]:45} {team[:22]:22} fair {fair:.3f} ({g['nb']} books) "
                  f"real {band[2]:.1%}  SportyBet {p:.2f}  value {band[2] * p:.3f}")
            if ok:
                legs.append(r)
    print(f"\nmatched to SportyBet: {seen}; Tier 1 legs passing price >= 1.20 and value >= 1.02: {len(legs)}")
    for r in legs:
        r["now"] = price_now(r) or 0
    legs = [r for r in legs if r["now"] >= a.min_price and r["est"] * r["now"] >= 1.02]
    out = HERE / "reports" / f"bk_consensus_picks_{dt.date.today()}.json"
    res = {"legs": legs}
    if a.book and legs:
        code, odds, n = book(legs)
        ch = 1.0
        for r in legs:
            ch *= r["est"]
        res.update(code=code, odds=odds, chance=ch)
        print(f"BOOKED {code}: {n} legs, odds {odds}, all-win chance {ch:.1%}")
    out.write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
    print("saved", out)


if __name__ == "__main__":
    main()
