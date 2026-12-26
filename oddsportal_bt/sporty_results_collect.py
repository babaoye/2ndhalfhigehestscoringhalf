"""SportyBet's own results history (free, public): every ended match of a sport, day by day, with game/period scores.

Found 26 Dec 2026: factsCenter/eventResultList?sportId=sr:sport:N&startTime=ms&endTime=ms&pageSize=100&pageNum=P
returns SportyBet's results (totalNum per day ~1,100 for table tennis) with setScore, gameScore (points of each game)
and the same eventIds, team names and tournaments as the price archive. It keeps between 200 and 365 days.
This gives player history in exactly the competitions SportyBet offers (Setka Cup, TT Cup, TT Elite, Czech Liga Pro),
which Flashscore (10k-per-season cap, nothing after mid-2024) and Sportradar (no TT season history) do not.
NO prices: value must still be tested on the price archive (sporty_archive.py).

Output: tracking/sporty_results/{sport}/YYYY-MM-DD.jsonl.gz  (one line per event, raw SportyBet fields)
    python sporty_results_collect.py 20             table tennis (sport id 20), today-1 back to the first empty day
    python sporty_results_collect.py 20 --days 30   only the last 30 days
Past days already saved are skipped (resumable). Polite: one request at a time, ~2/s.
"""
import argparse, datetime as dt, gzip, json, time
from pathlib import Path

from book_favs import http, LAGOS

HERE = Path(__file__).parent
ROOT = HERE.parent / "tracking" / "sporty_results"
U = "https://www.sportybet.com/api/ng/factsCenter/eventResultList?pageNum={p}&pageSize=100&sportId=sr%3Asport%3A{s}&startTime={a}&endTime={b}"


def day(sport, d0):
    a = int(dt.datetime.combine(d0, dt.time(), LAGOS).timestamp() * 1000)
    b = a + 86400 * 1000 - 1
    evs, total = {}, None
    for p in range(1, 200):
        d = {}
        for k in range(4):
            try:
                d = http(U.format(p=p, s=sport, a=a, b=b)).get("data") or {}
                break
            except Exception:
                time.sleep(3 * (k + 1))
        total = d.get("totalNum", total)
        got = 0
        for t in d.get("tournaments") or []:
            for e in t.get("events") or []:
                evs[e["eventId"]] = e
                got += 1
        time.sleep(0.5)
        if not got or (total is not None and len(evs) >= total):
            break
    return total, list(evs.values())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sport", type=int)
    ap.add_argument("--days", type=int, default=400)
    a = ap.parse_args()
    out = ROOT / str(a.sport)
    out.mkdir(parents=True, exist_ok=True)
    today = dt.datetime.now(LAGOS).date()
    empty = 0
    for i in range(1, a.days + 1):
        d0 = today - dt.timedelta(days=i)
        f = out / f"{d0}.jsonl.gz"
        if f.exists():
            continue
        total, evs = day(a.sport, d0)
        if not evs:
            empty += 1
            print(f"{d0}: empty", flush=True)
            if empty >= 3:
                print("3 empty days in a row: reached the start of SportyBet's history", flush=True)
                break
            continue
        empty = 0
        with gzip.open(f, "wt", encoding="utf-8") as fh:
            for e in evs:
                fh.write(json.dumps(e) + "\n")
        print(f"{d0}: {len(evs)} of {total}", flush=True)


if __name__ == "__main__":
    main()
