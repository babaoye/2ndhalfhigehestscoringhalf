"""Sportradar football history backfill (DATA_GAPS B1). Free, no login: the same gismo feed SportyBet's stats use.

Sportradar keeps match timelines for only about 12 months, and the daily saver (sr_results.py) started on 2026-12-20.
This saves every finished match of the last ~12 months that is still there, before it rolls out of the window:
  timeline  match_timeline: every event with its minute and team (goal kicks, throw-ins, offsides, corners, cards,
            shots on/off target, saves, free kicks, goals, period scores)
  stats     match_detailsextended: team totals, full match and by half (corners, shots incl. blocked, fouls,
            goal kicks, throw-ins, offsides ...)
plus the fixture row (teams, kick-off, result, period scores).

Competitions, in this order:
  1. the 22 backtested leagues (FS_LG in longshot.py), Sportradar ids checked by season name on 2026-12-20
  2. every other football competition seen in the SportyBet price archive, most listed first
A season is skipped when its 3 newest finished matches return no timeline (Sportradar does not cover it).

Output: tracking/sportradar_history/{utid}_{seasonid}_{runtime}.jsonl.gz, one JSON line per match:
          {eventId, utid, season, uts, fixture, timeline, stats}
        tracking/sportradar_history/done.txt     match ids saved, or "gone" (no timeline any more)
        tracking/sportradar_history/competitions.json   SportyBet tour name -> Sportradar utid
Resumable. Usage (from oddsportal_bt/):
  python collect_sr_history.py [--only22] [--days 400]
  python collect_sr_history.py status
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import glob
import gzip
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from book_favs import http

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "tracking" / "sportradar_history"
ARCH = HERE.parent / "tracking" / "sportybet_archive"
DONE = OUT / "done.txt"
COMP = OUT / "competitions.json"
SR = "https://stats.fn.sportradar.com/sportybet/en/Europe:Berlin/gismo/"
LEAGUES22 = {"England - Premier League": 17, "England - Championship": 18, "Spain - LaLiga": 8, "Spain - LaLiga 2": 54,
             "Italy - Serie A": 23, "Italy - Serie B": 53, "Germany - Bundesliga": 35, "Germany - 2. Bundesliga": 44,
             "France - Ligue 1": 34, "Netherlands - Eredivisie": 37, "Portugal - Liga Portugal": 238,
             "Turkiye - Super Lig": 52, "Greece - Super League": 185, "Romania - Superliga": 152,
             "Switzerland - Super League": 215, "Scotland - Premiership": 36, "Japan - J1 League": 196,
             "Belgium - Pro League": 38, "Norway - Eliteserien": 20, "Czechia - 1. Liga": 172,
             "Poland - Ekstraklasa": 202, "Denmark - Superliga": 39}


def get(path):
    for i in range(3):
        try:
            d = http(SR + path)["doc"][0]
            return None if d.get("event") == "exception" else d.get("data")
        except Exception:
            time.sleep(2 * (i + 1))
    return None


def competitions() -> list[tuple[str, int]]:
    known = json.loads(COMP.read_text(encoding="utf-8")) if COMP.exists() else {}
    known.update(LEAGUES22)
    count = collections.Counter()
    sample = {}
    for f in glob.glob(str(ARCH / "*" / "*_football.jsonl.gz")):
        with gzip.open(f, "rt", encoding="utf-8") as fh:
            for line in fh:
                g = json.loads(line)
                count[g["tour"]] += 1
                sample.setdefault(g["tour"], g["eventId"])
    for tour in count:
        if tour not in known:
            info = get(f"match_info/{sample[tour].split(':')[-1]}") or {}
            u = (info.get("match") or {}).get("_utid")
            if u:
                known[tour] = int(u)
            time.sleep(0.2)
    OUT.mkdir(parents=True, exist_ok=True)
    COMP.write_text(json.dumps(known, indent=1, ensure_ascii=False), encoding="utf-8")
    first = [(t, u) for t, u in LEAGUES22.items()]
    rest = sorted(((t, u) for t, u in known.items() if t not in LEAGUES22), key=lambda x: -count.get(x[0], 0))
    seen, out = set(), []
    for t, u in first + rest:
        if u not in seen:
            seen.add(u)
            out.append((t, u))
    return out


def _date(s: str) -> dt.date | None:
    try:
        return dt.datetime.strptime(s, "%d/%m/%y").date()
    except Exception:
        return None


def fetch(m):
    mid = m["_id"]
    tl = get(f"match_timeline/{mid}")
    if not tl or not tl.get("events"):
        return mid, None
    st = get(f"match_detailsextended/{mid}")
    return mid, {"timeline": tl, "stats": st}


def run(only22: bool, days: int) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    done = set(DONE.read_text().split()) if DONE.exists() else set()
    now = time.time()
    since = now - days * 86400
    comps = competitions()
    if only22:
        comps = [c for c in comps if c[0] in LEAGUES22]
    print(f"{len(comps)} competitions, matches since {dt.date.fromtimestamp(since)}", flush=True)
    t0, total = time.time(), 0
    for tour, utid in comps:
        seasons = (get(f"uniquetournament_seasons/{utid}") or {}).get("seasons") or []
        for s in seasons:
            end = _date((s.get("end") or {}).get("date", ""))
            if end and end < dt.date.fromtimestamp(since):
                continue
            fx = get(f"stats_season_fixtures2/{s['_id']}") or {}
            ms = [m for m in fx.get("matches") or []
                  if since <= ((m.get("time") or {}).get("uts") or 0) <= now - 3 * 3600
                  and (m.get("result") or {}).get("home") is not None
                  and not (m.get("canceled") or m.get("postponed") or m.get("walkover"))]
            ms.sort(key=lambda m: m["time"]["uts"])
            todo = [m for m in ms if str(m["_id"]) not in done]
            if not todo:
                continue
            # coverage probe on the NEWEST 3 (the oldest may already be out of the ~12-month window): none -> skip season
            if not any(r for _, r in (fetch(m) for m in todo[-3:])):
                print(f"  skip {tour} | {s.get('name')}: no timelines ({len(todo)} matches)", flush=True)
                continue
            # matches already out of the window come back empty: they are marked done ("gone") and not retried
            # one new file per run and season, written under .part and renamed when complete; ids marked done only
            # after that, so a stopped run never leaves a broken file or a match marked done but not saved
            path = OUT / f"{utid}_{s['_id']}_{int(time.time())}.jsonl.gz"
            part = path.with_name(path.name + ".part")
            saved = gone = 0
            with gzip.open(part, "wt", encoding="utf-8") as fh, ThreadPoolExecutor(4) as ex:
                for m, (_, r) in zip(todo, ex.map(fetch, todo)):
                    if r:
                        fh.write(json.dumps({"eventId": f"sr:match:{m['_id']}", "utid": utid, "season": s["_id"],
                                             "uts": m["time"]["uts"], "fixture": m, **r}) + "\n")
                        saved += 1
                    else:
                        gone += 1
            part.replace(path)
            with open(DONE, "a") as dn:
                dn.write("".join(f"{m['_id']}\n" for m in todo))
            done |= {str(m["_id"]) for m in todo}
            total += saved
            print(f"DONE {tour} | {s.get('name')}: +{saved} saved, {gone} without timeline "
                  f"(total {total}, {(time.time() - t0) / 60:.0f} min)", flush=True)
    print("ALL DONE", flush=True)


def status() -> None:
    n = collections.Counter()
    for f in OUT.glob("*.jsonl.gz"):
        with gzip.open(f, "rt", encoding="utf-8") as fh:
            n[f.name.split("_")[0]] += sum(1 for _ in fh)
    comp = {v: k for k, v in json.loads(COMP.read_text(encoding="utf-8")).items()} if COMP.exists() else {}
    for u, c in n.most_common():
        print(f"{c:6d}  {comp.get(int(u), u)}")
    print("total", sum(n.values()))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="run", choices=["run", "status"])
    ap.add_argument("--only22", action="store_true")
    ap.add_argument("--days", type=int, default=400)
    a = ap.parse_args()
    status() if a.cmd == "status" else run(a.only22, a.days)
