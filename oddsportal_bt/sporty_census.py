"""SportyBet market census: what SportyBet ACTUALLY offers, sport by sport, so models are built for real markets.

For each sport: samples upcoming events (next 3 days, max 4 per tournament, no SRL/virtual), opens every event's full
market list, and records per market:
  coverage      share of sampled events that carry it
  lines/event   how many lines of it an event gets (1 = single line; >1 = a ladder of lines)
  short/event   selections priced 1.15-1.45 per event: the zone where Tier 1 legs live (82%+ at 1.20+)
  min price     median of the shortest price per event
plus, from the KNOWLEDGE rules below: data needed to model + settle it, free source, and our status.

  python sporty_census.py          -> reports/sporty_census.json + tracking/SPORTYBET_MARKETS.md
  python sporty_census.py --doc    rewrite the .md from the saved census after editing KNOWLEDGE (no download)
Re-run monthly (markets change); keep KNOWLEDGE in step with tracking/TESTED_MARKETS.md.
"""
import collections, datetime as dt, json, re, statistics as S, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from book_favs import http, sporty_all

HERE = Path(__file__).parent
DOC = HERE.parent / "tracking" / "SPORTYBET_MARKETS.md"
VIRTUAL = {"eSoccer", "eBasketball", "eTennis", "vFootball"}  # computer-simulated or console games: no real-world data
SKIP = re.compile(r"srl|simulated", re.I)  # simulated-reality copies of real leagues inside real sports
PER_TOUR = 4
PER_SPORT = {"Football": 450}  # others: 200


def sport_list():
    """every sport SportyBet lists right now, A-Z: {numeric id: name}"""
    d = http("https://www.sportybet.com/api/ng/factsCenter/sportList?productId=3")["data"]
    return {int(x["id"].split(":")[-1]): x["name"] for x in sorted(d, key=lambda x: x["name"].lower())}

# (sport or "*", regex on the normalised market name) -> (data needed, free source, status). First match wins.
KNOWLEDGE = [
    ("Football", r"shots on target|shots on goal", "SOT per team/half", "FootyStats CSV, Sportradar, Flashscore", "FT SOT: TESTED + WIRED (fb_stats_picks). 1H SOT: not tested"),
    ("Football", r"shots outside|outside the box", "shots outside box", "Flashscore 2026/27 only (no older seasons), Sportradar (~12 months)", "not tested: no multi-season history yet"),
    ("Football", r"\bshots\b", "total shots INCL. blocked (SportyBet's count)", "Flashscore flashscore.db (5 seasons, FT + 1H, blocked included), Sportradar", "old test used the wrong definition (excl. blocked): retest on Flashscore, NOT wired"),
    ("Football", r"last corner", "order of corners (which team takes the last one)", "Sportradar match_timeline (~12 months)", "not tested"),
    ("Football", r"corner", "corners FT + 1H, per team", "FootyStats (FT), Flashscore flashscore.db (FT + 1H, 5 seasons), Sportradar", "FT corners O/U: TESTED + WIRED; most corners home: TESTED + WIRED; 1H corners, corner handicap/range: not tested (data on disk)"),
    ("Football", r"booking points", "yellow/red cards", "FootyStats, Sportradar", "TESTED + WIRED (gap_picks)"),
    ("Football", r"booking|cards|sending off|carded", "cards per team/half", "FootyStats, Sportradar, Flashscore (a missing card row means 0)", "FT + 1H team bookings: TESTED + WIRED; 2H match cards: TESTED + WIRED; 1H match bookings Over: FAIL"),
    ("Football", r"foul", "fouls per team", "FootyStats, Flashscore", "TESTED: weak (match fouls Under fails by league); not wired"),
    ("Football", r"each goalkeeper|player saves", "team saves per half (one keeper plays 90 min in ~98% of games)", "Flashscore flashscore.db (5 seasons, FT + 1H), Sportradar", "not tested: team-saves proxy, data on disk"),
    ("Football", r"goal kick|tackle|posts|crossbar", "per-team counts by half", "Sportradar match_detailsextended (cache_sr: 5,093 games, ~12 months) + Flashscore 2026/27 only", "not tested: Flashscore has no history before 2026/27; daily Sportradar saver builds it"),
    ("Football", r"throw|offside|saves", "per-team counts FT + 1H", "Flashscore flashscore.db (5 seasons, FT + 1H), Sportradar", "not tested: data on disk; compare with Sportradar (SportyBet settles on it) first"),
    ("Football", r"substitution|penalty|header", "match incidents with minutes (subs, penalties, goal type)", "Flashscore incidents, Sportradar match_timeline", "not tested"),
    ("Football", r"team to score in both halves", "FT/HT scores", "football-data, FootyStats", "No side: TESTED + WIRED (gap_picks); Yes side: not tested"),
    ("Football", r"teams to score|in a row|no draw both teams|both teams to score in both halves", "FT/HT scores + goal order (team-level, not player data)", "football-data, FootyStats goal timings", "not tested"),
    ("Football", r"player|goalscorer|scorer|assist|to score|free.kick|first player|anytime", "player-level stats + lineups + minutes", "FBref/Understat player match logs (top leagues), Flashscore lineups 2026/27", "not tested: needs a player-log collector (high effort)"),
    ("Football", r"correct score|exact|multiscores|ht/ft|half time/full time|halftime/fulltime|winning margin|goal range|goal bounds|excluded|when will|minute|1up|2up|never down|in a row|lead by", "scores / goal times", "football-data, FootyStats", "skip: too unlikely to reach 82%"),
    ("Football", r"early goals", "goal minutes", "FootyStats goal timings", "different from the tested market: NOT wired"),
    ("Football", r"double chance|draw no bet|handicap|1x2|either half|both halves|to nil|clean sheet|score in both|gg|both teams|multigoals|odd/even|over/under|highest scoring half|win both", "FT/HT scores + pre-match 1X2 and O/U prices", "football-data, FootyStats", "DC, AH +1.5, win either half, win to nil No, score both halves No, 2H O/U, multigoals 1-5/1-6: TESTED + WIRED (gap_picks); team/1H goals O/U: WIRED; GG/NG, HSH: FAIL"),
    ("Ice Hockey", r"player", "player shots/saves/points", "NHL API: downloaded (tracking/nhl/nhl_boxscores.db, 3,936 games 2023/24-2025/26)", "not tested: data on disk"),
    ("Ice Hockey", r"period", "period scores", "OddsPortal op_backtest.db", "period Over 0.5 (2nd/3rd): TESTED pass, not wired"),
    ("Ice Hockey", r"over/under|total", "regular-time goals per team", "OddsPortal, NHL API", "team/match totals: TESTED + WIRED (hk_tier)"),
    ("Ice Hockey", r"gg/ng|handicap|double chance|1x2|winner", "scores + odds", "OddsPortal", "GG, AH home +1.5 (85%+), DC 1X: TESTED pass, not wired; favourites: no edge"),
    ("Tennis", r"total games|games", "games per player / set", "tennis-data, TennisMyLife (tracking/tdata)", "player games Over: TESTED + WIRED; 1st set Over 7.5: TESTED pass, not wired"),
    ("Tennis", r"to win a set|set", "set scores", "tennis-data", "fav to win a set, fav wins 1st set: TESTED pass, not wired; dog to win a set: FAIL"),
    ("Tennis", r"winner", "match odds", "tennis-data", "favourites: small edge, loses at SportyBet prices"),
    ("Cricket", r"both teams to score", "innings totals", "Cricsheet (tracking/cricket)", "TESTED pass + WIRED (cricket_picks); edge mainly IPL"),
    ("Cricket", r"dismissal", "ball-by-ball wickets", "Cricsheet", "T20 per-over no dismissal: FAIL; ODI: pass but rarely offered at 1.20+"),
    ("Cricket", r"any player to score|milestone", "batter innings", "Cricsheet", "ODI 1st-inns any 50 Yes: TESTED pass, not wired"),
    ("Cricket", r"overs # to #", "runs per over range (ball-by-ball)", "Cricsheet zips on disk (tracking/cricket/zips); overs table not built yet", "not tested"),
    ("Cricket", r"PLAYER", "batter runs per innings", "Cricsheet (tracking/cricket/cricket.db batters table)", "not tested"),
    ("Cricket", r".", "ball-by-ball", "Cricsheet", "mostly single 50/50 lines: low Tier 1 potential"),
    ("Basketball", r".", "box scores", "OddsPortal, API-Basketball archive", "totals + favourites FAILED out of sample"),
    ("Handball", r".", "scores + half scores", "OddsPortal op_backtest.db (3,802 games)", "form model honest, but SportyBet offers single 50/50 lines: NOT wired"),
    ("Volleyball", r".", "set scores", "OddsPortal op_backtest.db (3,872 games)", "odds-based tests untrusted (in-play closing prices); form-only test to do: NOT wired"),
    ("Rugby", r".", "scores + half scores", "OddsPortal op_backtest.db (1,071 games)", "form-only test to do: NOT wired"),
    ("American Football", r".", "play-by-play, player stats", "nflverse (tracking/nfl: 2019-2024; 2025 player file not published yet)", "downloaded, not tested"),
    ("Darts", r"180|checkout", "180s, checkouts per player", "Flashscore darts / dartsdatabase (not collected)", "not tested"),
    ("Darts", r".", "180s, checkouts", "Flashscore darts / dartsdatabase (not collected)", "not tested"),
    ("Table Tennis", r".", "set/point scores", "OddsPortal (not collected), Flashscore", "not tested: mostly winner/handicap/totals"),
    ("Boxing", r".", "fight results incl. method and round", "BoxRec (login), Wikipedia", "not tested: winner-type markets"),
    ("MMA", r".", "fight results incl. method and round", "UFCStats.com (free)", "not tested: winner-type markets"),
    ("Snooker", r".", "frame scores", "CueTracker (free)", "not tested"),
    ("Baseball", r".", "inning scores", "Retrosheet / MLB Stats API (free)", "not tested (off-season)"),
    ("Futsal", r".", "scores", "Flashscore", "not tested"),
    ("ESport Dota", r".", "map results, kills, towers", "OpenDota API (free)", "not tested"),
    ("eSoccer", r".", "console-game results", "none reliable", "VIRTUAL: not modellable, never Tier 1"),
    ("eBasketball", r".", "console-game results", "none reliable", "VIRTUAL: not modellable, never Tier 1"),
    ("eTennis", r".", "simulated results", "none", "VIRTUAL: not modellable, never Tier 1"),
    ("vFootball", r".", "random-number simulation", "none", "VIRTUAL (RNG): never bet as Tier 1"),
    ("*", r".", "-", "-", "not tested"),
]


def norm(desc, e):
    d = desc or ""
    for k, tag in (("homeTeamName", "HOME"), ("awayTeamName", "AWAY")):
        if e.get(k):
            d = d.replace(e[k], tag)
    d = re.sub(r"[A-Z][a-zA-Z'\-]+, [A-Z][a-zA-Z'\-. ]+", "PLAYER", d)
    d = re.sub(r"\d+(\.\d+)?", "#", d)
    return d.strip()


def know(sport, name):
    for sp, rx, *rest in KNOWLEDGE:
        if sp in (sport, "*") and re.search(rx, name, re.I):
            return rest
    return ["-", "-", "not tested"]


def detail(e):
    for i in range(3):
        try:
            d = http(f"https://www.sportybet.com/api/ng/factsCenter/event?eventId={e['eventId']}&productId=3").get("data") or {}
            if d.get("markets"):
                return e, d["markets"]
        except Exception:
            pass
        time.sleep(2 + 2 * i)
    return e, []


def census():
    out = {}
    for sid, sport in sport_list().items():
        try:
            evs = [e for e in sporty_all(sid) if sport in VIRTUAL or not SKIP.search(e.get("_tour", ""))]
        except Exception as ex:
            print(sport, "list failed:", ex); continue
        per = collections.Counter(); pick = []
        for e in evs:
            if per[e["_tour"]] < PER_TOUR and len(pick) < PER_SPORT.get(sport, 200):
                per[e["_tour"]] += 1; pick.append(e)
        with ThreadPoolExecutor(6) as ex:
            det = [x for x in ex.map(detail, pick) if x[1]]
        M = collections.defaultdict(lambda: {"events": set(), "lines": [], "short": [], "minp": [], "example": None})
        for e, mk in det:
            by = collections.defaultdict(list)
            for m in mk:
                by[(str(m.get("id")), norm(m.get("desc"), e))].append(m)
            for key, ms in by.items():
                r = M[key]
                prices = [float(o["odds"]) for m in ms for o in m.get("outcomes") or [] if o.get("odds") and float(o["odds"]) > 1.0]
                if not prices:
                    continue
                r["events"].add(e["eventId"]); r["lines"].append(len(ms))
                r["short"].append(sum(1.15 <= p <= 1.45 for p in prices)); r["minp"].append(min(prices))
                r["example"] = r["example"] or f"{ms[0].get('desc')} [{ms[0].get('specifier') or ''}]"
        n = len(det)
        if not n:
            out[sport] = {"events_total": len(evs), "sampled": 0, "markets": []}; continue
        rows = []
        for (mid, name), r in M.items():
            if not r["events"]:
                continue
            rows.append({"id": mid, "name": name, "coverage": len(r["events"]) / n, "lines": S.mean(r["lines"]),
                         "short": S.mean(r["short"]), "minp": S.median(r["minp"]), "example": r["example"],
                         "know": know(sport, name)})
        out[sport] = {"events_total": len(evs), "sampled": n, "markets": sorted(rows, key=lambda x: -x["coverage"])}
        print(f"{sport}: {len(evs)} events, sampled {n}, {len(rows)} market types")
    return out


def write_doc(C):
    L = [f"# SportyBet market census ({dt.date.today()})", "",
         "Generated by `oddsportal_bt/sporty_census.py` from live SportyBet events: every sport SportyBet lists, A to Z, up to 4 games per tournament. Simulated 'SRL' copies of real leagues are skipped.",
         "Re-run monthly. Edit the KNOWLEDGE table in the script, not this file.", "",
         "**How to read it:**",
         "- **Coverage**: share of games that carry the market.",
         "- **Lines**: lines per game. 1 means a single line, usually priced near 50/50. More than 1 means a ladder.",
         "- **Short**: selections per game priced 1.15–1.45. Tier 1 legs (82%+ at 1.20+) can only come from markets where Short > 0.",
         "- **Min price**: median of the shortest price per game.", "",
         "**Tier 1 potential:** HIGH means Short ≥ 1 per game; some means 0.3–1; none means below 0.3.", "",
         "**Player props:** player-specific markets are grouped as PLAYER. Team names show as HOME/AWAY.", ""]
    L += ["## Summary", "", "| Sport | Games listed | Sampled | Market types | With Tier 1 potential |", "|---|---|---|---|---|"]
    for sp, d in C.items():
        hi = sum(m["short"] >= 0.3 and m["coverage"] >= 0.2 for m in d["markets"])
        L.append(f"| {sp} | {d['events_total']} | {d['sampled']} | {len(d['markets'])} | {hi} |")
    for sp, d in C.items():
        if not d["markets"]:
            continue
        L += ["", f"## {sp}", "", f"{d['events_total']} games listed, {d['sampled']} sampled. EVERY market seen, most common first:", "",
              "| ID | Market | Coverage | Lines | Short | Min price | Tier 1 potential | Data needed | Free source | Our status |",
              "|---|---|---|---|---|---|---|---|---|---|"]
        for m in d["markets"]:
            pot = "HIGH" if m["short"] >= 1 else ("some" if m["short"] >= 0.3 else "none")
            k = m["know"]
            L.append(f"| {m['id']} | {m['name'][:60]} | {m['coverage']:.0%} | {m['lines']:.1f} | {m['short']:.1f} | {m['minp']:.2f} | {pot} | {k[0]} | {k[1]} | {k[2]} |")
    DOC.write_text("\n".join(L) + "\n", encoding="utf-8")


if __name__ == "__main__":
    if "--doc" in __import__("sys").argv:  # re-label the saved census with the current KNOWLEDGE rules, no re-download
        C = json.loads((HERE / "reports" / "sporty_census.json").read_text())
        for sport, d in C.items():
            for m in d["markets"]:
                m["know"] = know(sport, m["name"])
    else:
        C = census()
    (HERE / "reports" / "sporty_census.json").write_text(json.dumps(C, indent=1))
    write_doc(C)
    print("written", DOC)
