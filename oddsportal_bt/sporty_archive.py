"""SportyBet price archive: snapshot EVERY market SportyBet offers for games starting soon, so that later backtests can use
SportyBet's REAL lines and prices (OddsPortal and the free CSVs only carry 1X2 / main lines, and closing prices that
may be in-play). SportyBet eventIds are Sportradar match ids ("sr:match:N"), so results can be joined later from
Sportradar (match_detailsextended / match_timeline) or Flashscore.

Output: tracking/sportybet_archive/YYYY-MM-DD/HHMM_<sport>.jsonl.gz, one line per game:
  {"eventId", "sport", "tour", "home", "away", "start" (unix ms), "captured" (unix s), "markets": [{id, desc, specifier,
   outcomes: [{id, desc, odds, p, active}]}]}   p = SportyBet's own no-margin chance ("probability"; saved from 2026-12-20 night)
Run twice a day (e.g. 09:00 and 17:00 Lagos): each run saves games starting within --hours (default 14), so every
game gets a snapshot a few hours before kick-off. Virtual/SRL games are skipped.

  python sporty_archive.py [--hours 14] [--sports 1,4,5,...]   (default: every real sport SportyBet lists, A to Z)
  python sporty_archive.py status          games and size archived per day
"""
import argparse, collections, datetime as dt, gzip, json, re, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from book_favs import http, sporty_all

HERE = Path(__file__).parent
ROOT = HERE.parent / "tracking" / "sportybet_archive"
VIRTUAL = {"eSoccer", "eBasketball", "eTennis", "vFootball"}  # simulated/console games: not archived (no real-world data to model)


def sport_list():
    """every REAL sport SportyBet lists right now: {numeric id: file-name slug}"""
    d = http("https://www.sportybet.com/api/ng/factsCenter/sportList?productId=3")["data"]
    return {int(x["id"].split(":")[-1]): x["name"].lower().replace(" ", "-") for x in d if x["name"] not in VIRTUAL}
SKIP = re.compile(r"srl|simulated|virtual|esoccer|ebasketball|cyber", re.I)


def detail(e):
    for i in range(3):
        try:
            d = http(f"https://www.sportybet.com/api/ng/factsCenter/event?eventId={e['eventId']}&productId=3").get("data") or {}
            if d.get("markets"):
                return e, d["markets"]
        except Exception:
            pass
        time.sleep(2 + 2 * i)
    return e, None


def run(hours, sports):
    SPORTS = sport_list()
    sports = sports or list(SPORTS)
    now = time.time()
    day = ROOT / dt.datetime.now().strftime("%Y-%m-%d")
    day.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%H%M")
    for sid in sports:
        name = SPORTS.get(sid, str(sid))
        try:
            evs = [e for e in sporty_all(sid) if now < e.get("estimateStartTime", 0) / 1000 <= now + hours * 3600
                   and not SKIP.search(e.get("_tour", ""))]
        except Exception as ex:
            print(f"{name}: list failed ({ex})"); continue
        if not evs:
            continue
        with ThreadPoolExecutor(6) as ex:
            got = list(ex.map(detail, evs))
        f = day / f"{stamp}_{name}.jsonl.gz"
        ok = 0
        with gzip.open(f, "wt", encoding="utf-8") as out:
            for e, mk in got:
                if not mk:
                    continue
                ok += 1
                out.write(json.dumps({"eventId": e["eventId"], "sport": name, "tour": e.get("_tour"), "home": e.get("homeTeamName"),
                                      "away": e.get("awayTeamName"), "start": e.get("estimateStartTime"), "captured": int(time.time()),
                                      "markets": [{"id": str(m.get("id")), "desc": m.get("desc"), "specifier": m.get("specifier"),
                                                   "outcomes": [{"id": o.get("id"), "desc": o.get("desc"), "odds": o.get("odds"),
                                                                 "p": o.get("probability"), "active": o.get("isActive", 1)} for o in m.get("outcomes") or []]}
                                                  for m in mk]}) + "\n")
        print(f"{name}: {ok}/{len(evs)} games saved -> {f.name} ({f.stat().st_size / 1e6:.1f} MB)")


def status():
    for day in sorted(p for p in ROOT.glob("*") if p.is_dir()):
        c, size = collections.Counter(), 0
        for f in day.glob("*.jsonl.gz"):
            size += f.stat().st_size
            with gzip.open(f, "rt", encoding="utf-8") as fh:
                c[f.name.split("_", 1)[1].split(".")[0]] += sum(1 for _ in fh)
        print(f"{day.name}: {sum(c.values())} snapshots, {size / 1e6:.1f} MB | {dict(c)}")


if __name__ == "__main__":
    if sys.argv[1:2] == ["status"]:
        status(); sys.exit()
    ap = argparse.ArgumentParser()
    ap.add_argument("--hours", type=float, default=14)
    ap.add_argument("--sports", default="", help="numeric SportyBet sport ids, e.g. 1,4,5 (default: every real sport listed)")
    a = ap.parse_args()
    run(a.hours, [int(s) for s in a.sports.split(",") if s])
