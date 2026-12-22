"""Live NHL player-prop legs (SportyBet 777 shots on goal X+, 719 goalie saves X+, 768 points X+) with the SAME model
and fitted parameters as nhl_props_backtest.py, tiered ONLY from its results (reports/nhl_props_calib.json).

Checks (verified 2026-12-20, see nhl_props_backtest.py docstring):
  - player matching: SportyBet "Last, First" -> NHL "F. Last" + one of the two teams in the game (current season);
    zero or 2+ matches -> skipped, never guessed. Unmapped team names -> skipped and printed.
  - skaters must have played in their team's most recent game (SportyBet's hockey rules are silent on skaters who do
    not play, so scratched/injured players are avoided).
  - goalies: SportyBet voids the bet if the goalie does not start (rule verified), so no extra check.
  - SportyBet's chance = the outcome's "probability" field (its no-margin chance: sums to 1.000 on 1X2/totals;
    props carry ~27% margin). Rule: our model 0-15 points above it, price >= 1.20.
  - Tier 1 = the leg's model band wins >= 82% overall (n >= 200) AND in TEST (n >= 100, >= 82%); Tier 2 = >= 78%.

  python nhl_props_picks.py [--to YYYY-MM-DD] [--update]    (--update first adds the newest finished NHL games)
      -> reports/nhl_props_picks_{today}.json  (read by longshot.py)
"""
import argparse, collections, datetime as dt, json, math, re, statistics as S, subprocess, sys, time, unicodedata
from pathlib import Path

from book_favs import http, sporty_all, LAGOS
from sporty_archive import sport_list
from nhl_props_backtest import load, nb_ge, Phi, band, mins

HERE = Path(__file__).parent
CAL = json.load(open(HERE / "reports" / "nhl_props_calib.json"))
PAR, CALIB = CAL["params"], CAL["calib"]
TEAM = {"Anaheim Ducks": "ANA", "Boston Bruins": "BOS", "Buffalo Sabres": "BUF", "Carolina Hurricanes": "CAR",
        "Columbus Blue Jackets": "CBJ", "Calgary Flames": "CGY", "Chicago Blackhawks": "CHI", "Colorado Avalanche": "COL",
        "Dallas Stars": "DAL", "Detroit Red Wings": "DET", "Edmonton Oilers": "EDM", "Florida Panthers": "FLA",
        "Los Angeles Kings": "LAK", "Minnesota Wild": "MIN", "Montreal Canadiens": "MTL", "New Jersey Devils": "NJD",
        "Nashville Predators": "NSH", "New York Islanders": "NYI", "New York Rangers": "NYR", "Ottawa Senators": "OTT",
        "Philadelphia Flyers": "PHI", "Pittsburgh Penguins": "PIT", "Seattle Kraken": "SEA", "San Jose Sharks": "SJS",
        "St. Louis Blues": "STL", "Tampa Bay Lightning": "TBL", "Toronto Maple Leafs": "TOR", "Utah Mammoth": "UTA",
        "Utah Hockey Club": "UTA", "Vancouver Canucks": "VAN", "Vegas Golden Knights": "VGK", "Washington Capitals": "WSH",
        "Winnipeg Jets": "WPG"}
MKT = {"777": "sog", "768": "points", "719": "saves"}


def plain(s):
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower().replace(".", "").strip()


BANDS = ["0.70", "0.75", "0.80", "0.85", "0.90+"]


def threshold(market):
    """project pass rule: lowest band from which EVERY band up wins >= 82% with n >= 200, and the TEST games of those
    bands pooled number >= 100 and win >= 82%. None if no such band."""
    C, T = CALIB.get(market, {}), CALIB.get(market + " TEST", {})
    for i, b in enumerate(BANDS):
        up = BANDS[i:]
        if all(C.get(x, [0, 0])[1] >= 200 and C[x][0] / C[x][1] >= .82 for x in up):
            tw, tn = sum(T.get(x, [0, 0])[0] for x in up), sum(T.get(x, [0, 0])[1] for x in up)
            return b if tn >= 100 and tw / tn >= .82 else None
    return None


def tier(market, p):
    b = band(p)
    w, n = CALIB.get(market, {}).get(b, [0, 0])
    if n < 200:
        return None, None
    est = w / n
    t = threshold(market)
    if t and BANDS.index(b) >= BANDS.index(t):
        return 1, est
    return (2 if est >= .78 else None), est


def state():
    """histories up to the newest game in the database (same windows as the backtest)"""
    games, sk, gl = load()
    ph = collections.defaultdict(lambda: collections.deque(maxlen=40))
    tsf = collections.defaultdict(lambda: collections.deque(maxlen=20)); tsa = collections.defaultdict(lambda: collections.deque(maxlen=20))
    gh = collections.defaultdict(lambda: collections.deque(maxlen=30)); league = collections.deque(maxlen=400)
    last_game = {}   # team -> set of player ids who played its most recent game
    roster = collections.defaultdict(dict)  # team -> {(last name, initial): {player ids}} for the newest season
    newest = max(g[1] for g in games)
    for gid, season, date, home, away, hs, as_ in games:
        for _, t, pid, sog, pts, ast, gls, toi in sk[gid]:
            if sog is not None:
                ph[pid].append((sog, pts, ast, gls))
        for team, f, a in ((home, hs, as_), (away, as_, hs)):
            if f is not None and a is not None:
                tsf[team].append(f); tsa[team].append(a); league.append(f)
            last_game[team] = {r[2] for r in sk[gid] if r[1] == team} | {r[2] for r in gl[gid] if r[1] == team and mins(r[5]) > 0}
        for team in (home, away):
            gs = [r for r in gl[gid] if r[1] == team]
            if gs:
                st = max(gs, key=lambda r: mins(r[5]))
                if st[4]:
                    gh[st[2]].append((st[3], st[4]))
    import sqlite3
    from nhl_props_backtest import DB
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    for team, pid, nm in c.execute("select p.team, p.player_id, p.name from (select game_id, team, player_id, name from skaters "
                                   "union all select game_id, team, player_id, name from goalies) p join games g using(game_id) "
                                   "where g.season = ?", (newest,)):
        if ". " in (nm or ""):
            ini, last = nm.split(". ", 1)
            roster[team].setdefault((plain(last), plain(ini)[:1]), set()).add(pid)
    return dict(ph=ph, tsf=tsf, tsa=tsa, gh=gh, lg=S.mean(league), last=last_game, roster=roster)


def find(st, name, teams):
    """SportyBet 'Last, First' -> (player id, team) or None (no match / ambiguous)"""
    if "," not in name:
        return None
    last, first = (plain(x) for x in name.split(",", 1))
    hits = [(pid, t) for t in teams for pid in st["roster"][t].get((last, first[:1]), set())]
    return hits[0] if len(hits) == 1 else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--to", default=str(dt.date.today() + dt.timedelta(days=2)))
    ap.add_argument("--update", action="store_true")
    ap.add_argument("--debug", action="store_true")
    ap.add_argument("--min-price", type=float, default=1.20, help="user rule: 1.20; lower only to inspect")
    a = ap.parse_args()
    if a.update:
        subprocess.run([sys.executable, str(HERE / "collect_nhl_boxscores.py"), "--seasons", "20262027"], check=False)
    st = state()
    sid = next(k for k, v in sport_list().items() if v == "ice-hockey")
    end = dt.datetime.combine(dt.date.fromisoformat(a.to), dt.time(23, 59)).timestamp()
    now = time.time() + 30 * 60
    evs = [e for e in sporty_all(sid) if "NHL" in e.get("_tour", "") and now <= e.get("estimateStartTime", 0) / 1000 <= end]
    print(f"{len(evs)} NHL games on SportyBet now..{a.to}")
    legs, skipped = [], collections.Counter()
    for e in evs:
        home, away = TEAM.get(e["homeTeamName"]), TEAM.get(e["awayTeamName"])
        if not home or not away:
            print("  UNMAPPED team:", e["homeTeamName"], "/", e["awayTeamName"]); continue
        try:
            d = http(f"https://www.sportybet.com/api/ng/factsCenter/event?eventId={e['eventId']}&productId=3").get("data") or {}
        except RuntimeError as exc:  # one game whose page SportyBet will not serve must not stop the whole scan
            print("  SKIP (no SportyBet page):", e["homeTeamName"], "v", e["awayTeamName"], str(exc)[-60:]); continue
        for m in d.get("markets") or []:
            mk = MKT.get(str(m.get("id")))
            if not mk:
                continue
            for o in m.get("outcomes") or []:
                if not (o.get("odds") and o.get("probability") and o.get("isActive", 1)):
                    continue
                price, pb = float(o["odds"]), float(o["probability"])
                if price < a.min_price or price > 1.70:
                    continue
                k = int(re.sub(r"\D", "", o.get("playerScore") or "") or 0)
                hit = find(st, o.get("playerName", ""), (home, away))
                if not hit:
                    skipped["player not matched (none or ambiguous)"] += 1; continue
                pid, team = hit
                opp = away if team == home else home
                if mk == "saves":
                    G = st["gh"][pid]
                    if len(G) < 8 or len(st["tsf"][opp]) < 10:
                        skipped["goalie: too little history"] += 1; continue
                    svp = (sum(x[0] for x in G) + 0.900 * 300) / (sum(x[1] for x in G) + 300)
                    mu = (S.mean(st["tsf"][opp]) + S.mean(st["tsa"][team])) / 2 * svp
                    p = 1 - Phi((k - 0.5 - mu) / PAR["saves_sd"])
                else:
                    if pid not in st["last"].get(team, set()):
                        skipped["skater did not play his team's last game"] += 1; continue
                    H = st["ph"][pid]
                    if len(H) < 10:
                        skipped["skater: too little history"] += 1; continue
                    j = {"sog": 0, "points": 1}[mk]
                    v = [h[j] for h in H]
                    mu = 0.5 * S.mean(v[-10:]) + 0.5 * S.mean(v)
                    if mk == "sog" and len(st["tsa"][opp]) >= 10:
                        mu *= (S.mean(st["tsa"][opp]) / st["lg"]) ** 0.5
                    p = nb_ge(k, max(mu, 0.01), PAR.get(mk))
                market = f"{mk} {k}+"
                if a.debug:
                    print(f"    DBG {o['playerName'][:22]:22} {market:10} @{price:.2f} model {p:.0%} SportyBet {pb:.0%} mu {mu:.1f}")
                if p < 0.70:
                    skipped["model below 70%"] += 1; continue
                if not (0 <= p - pb <= 0.15):
                    skipped["model more than 15 pts above SportyBet" if p > pb else "model below SportyBet"] += 1; continue
                tr, est = tier(market, p)
                if not tr:
                    skipped["band not validated"] += 1; continue
                legs.append({"ko": dt.datetime.fromtimestamp(e["estimateStartTime"] / 1000, LAGOS).strftime("%Y-%m-%d %H:%M"),
                             "lg": e["_tour"], "game": f"{e['homeTeamName']} v {e['awayTeamName']}", "market": m.get("desc"),
                             "pick": f"{o['playerName']} {o['playerScore']}", "price": price, "book": pb, "model": p, "mu": mu,
                             "est": est, "tier": tr, "type": f"hockey player {market}", "sport": "hockey",
                             "eventId": e["eventId"], "marketId": str(m["id"]), "specifier": m.get("specifier") or "", "outcomeId": o["id"]})
        time.sleep(0.3)
    legs.sort(key=lambda r: (r["tier"], -r["est"]))
    print(f"{len(legs)} legs | Tier 1: {sum(r['tier'] == 1 for r in legs)} | skipped: {dict(skipped)}\n")
    for r in legs:
        print(f"  T{r['tier']} {r['ko'][5:]} {r['game'][:36]:36} | {r['pick'][:30]:30} @{r['price']:.2f} | model {r['model']:.0%} "
              f"SportyBet {r['book']:.0%} | backtest {r['est']:.1%}")
    (HERE / "reports" / f"nhl_props_picks_{dt.date.today()}.json").write_text(json.dumps(legs, indent=1))


if __name__ == "__main__":
    main()
