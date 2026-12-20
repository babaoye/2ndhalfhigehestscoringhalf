"""Sportradar results saver (tracking/ARCHIVE_PLAN.md, step A2): for every game in the SportyBet price archive that has
finished, save Sportradar's full result so each archived SportyBet price can later be settled for ANY market.

SportyBet eventIds are Sportradar match ids ("sr:match:N"), so the join is exact. Sportradar (free, no login) keeps
timelines only ~12 months, so this must run daily or the data is lost.

Saved per game (one JSON line): eventId, sport, start, status, and the raw Sportradar docs
  info      match_info: result, period scores, teams, referee, managers, venue
  timeline  match_timeline: every event with minute and team (goals, cards, corners, goal kicks, throw-ins, offsides,
            shots on/off target, saves, substitutions, penalties ...) where Sportradar covers the sport
  stats     match_detailsextended: team totals by period (corners, shots incl. blocked, fouls, goal kicks ...)
Output: tracking/sportradar_results/YYYY-MM-DD.jsonl.gz (by kick-off date); done.txt lists ids already saved.
Games not finished yet are retried on later runs for up to 5 days after kick-off.

  python sr_results.py            save every finished, unsaved game from the last 6 days of the price archive
  python sr_results.py status     games saved per day
"""
import collections, datetime as dt, gzip, json, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from book_favs import http

HERE = Path(__file__).parent
ARCH = HERE.parent / "tracking" / "sportybet_archive"
OUT = HERE.parent / "tracking" / "sportradar_results"
DONE = OUT / "done.txt"
SR = "https://stats.fn.sportradar.com/sportybet/en/Europe:Berlin/gismo/"
FINISHED = {"END", "AET", "AP", "AOT", "AFTER OT", "AFTER SO"}  # plus any status id >= 100
DEAD = {"Cancelled", "Canceled", "Abandoned", "Postponed", "Interrupted", "Walkover", "Retired", "Removed"}


def get(ep, mid):
    for i in range(3):
        try:
            d = http(f"{SR}{ep}/{mid}")["doc"][0]
            return None if d.get("event") == "exception" else d.get("data")
        except Exception:
            time.sleep(2 * (i + 1))
    return None


def candidates(now):
    """{eventId: (sport, start ms)} for archived games that kicked off 3h-5 days ago"""
    out = {}
    for day in sorted(p for p in ARCH.glob("*") if p.is_dir())[-6:]:
        for f in day.glob("*.jsonl.gz"):
            with gzip.open(f, "rt", encoding="utf-8") as fh:
                for line in fh:
                    g = json.loads(line)
                    st = (g.get("start") or 0) / 1000
                    if now - 5 * 86400 < st < now - 3 * 3600:
                        out[g["eventId"]] = (g["sport"], g["start"])
    return out


def fetch(item):
    eid, (sport, start) = item
    mid = eid.split(":")[-1]
    info = get("match_info", mid)
    m = (info or {}).get("match") or {}
    stt = m.get("status") or {}
    finished = stt.get("shortName") in FINISHED or (stt.get("_id") or 0) >= 100
    dead = stt.get("name") in DEAD or m.get("removed")
    if not (finished or dead):
        return eid, None  # not over yet (or no data): retry next run
    rec = {"eventId": eid, "sport": sport, "start": start, "status": stt.get("name"), "saved": int(time.time()), "info": info}
    if finished:
        rec["timeline"] = get("match_timeline", mid)
        rec["stats"] = get("match_detailsextended", mid)
    return eid, rec


def run():
    OUT.mkdir(parents=True, exist_ok=True)
    done = set(DONE.read_text().split()) if DONE.exists() else set()
    todo = {k: v for k, v in candidates(time.time()).items() if k not in done}
    print(f"{len(todo)} archived games to check")
    by_day, saved, waiting = collections.defaultdict(list), 0, 0
    with ThreadPoolExecutor(4) as ex:
        for eid, rec in ex.map(fetch, todo.items()):
            if rec is None:
                waiting += 1; continue
            by_day[dt.datetime.fromtimestamp(rec["start"] / 1000).strftime("%Y-%m-%d")].append(rec)
    with open(DONE, "a") as dn:
        for day, recs in by_day.items():
            with gzip.open(OUT / f"{day}.jsonl.gz", "at", encoding="utf-8") as fh:  # appends a gzip member; gzip.open reads all
                for r in recs:
                    fh.write(json.dumps(r) + "\n"); dn.write(r["eventId"] + "\n"); saved += 1
    print(f"saved {saved}, not finished yet {waiting}")


def status():
    for f in sorted(OUT.glob("*.jsonl.gz")):
        c = collections.Counter()
        with gzip.open(f, "rt", encoding="utf-8") as fh:
            for line in fh:
                r = json.loads(line); c[(r["sport"], bool(r.get("timeline")))] += 1
        sports = collections.Counter()
        for (sp, tl), n in c.items():
            sports[sp] += n
        tl = sum(n for (sp, t), n in c.items() if t)
        print(f"{f.stem}: {sum(c.values())} games, {tl} with timeline, {f.stat().st_size / 1e6:.1f} MB | {dict(sports)}")


if __name__ == "__main__":
    status() if sys.argv[1:2] == ["status"] else run()
