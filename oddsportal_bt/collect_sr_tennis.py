"""UTR Pro Tennis Tour + WTA + WTA 125K results and serve stats from Sportradar gismo (free, no login).
Sportradar is the feed SportyBet settles on (eventId = sr:match:N). It keeps about 12 months.

Verified 21 Dec 2026:
- config_tree_mini/41/0/5 (tennis): categories 2516 UTR Men (2,128 tournaments), 2517 UTR Women (1,704), 6 WTA (333),
  871 WTA 125K (229). Tournaments share "seasons" (one season = one week's draws), ~240 seasons per UTR category.
- stats_season_fixtures2/{season}: every match with set scores (periods p1..p5, ft), result, player ids. Oldest season
  starts 2025-12-14 (about 12 months back).
- match_detailsextended/{match}: aces (130), double faults (132), 1st/2nd serve pts won (137/138), break points won (139),
  service / receiver points won (141/1410), service games won (145), tiebreaks won (1188).

Usage (from oddsportal_bt/):
  python collect_sr_tennis.py results            # all seasons of the 4 categories (fast, ~800 requests)
  python collect_sr_tennis.py stats [--limit N]  # serve stats for finished matches, newest first (~1 request each)
  python collect_sr_tennis.py all                # results then stats
  python collect_sr_tennis.py status
Re-runs resume: seasons whose last match is older than 7 days are not fetched again; stats are fetched once per match.
Data: tracking/tdata/sr_tennis.db (+ raw responses in tracking/tdata/sr_tennis_cache/). Log: sr_tennis_log.txt
"""
import argparse, datetime as dt, gzip, json, sqlite3, sys, time, urllib.request
from pathlib import Path

SR = "https://stats.fn.sportradar.com/sportybet/en/Europe:Berlin/gismo/"
CATS = {2516: "UTR Men", 2517: "UTR Women", 6: "WTA", 871: "WTA 125K"}
ROOT = Path(__file__).resolve().parent.parent / "tracking" / "tdata"
DB, CACHE, LOG = ROOT / "sr_tennis.db", ROOT / "sr_tennis_cache", Path(__file__).resolve().parent / "sr_tennis_log.txt"
INTERVAL = 0.8
_last = [0.0]


def log(msg):
    line = f"{dt.datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def get(ep, cache=None):
    if cache and cache.exists():
        return json.loads(gzip.decompress(cache.read_bytes()))
    for i in range(5):
        wait = INTERVAL - (time.time() - _last[0])
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()
        try:
            req = urllib.request.Request(SR + ep, headers={"User-Agent": "Mozilla/5.0"})
            raw = urllib.request.urlopen(req, timeout=60).read()
            d = json.loads(raw)
            if cache:
                cache.parent.mkdir(parents=True, exist_ok=True)
                cache.write_bytes(gzip.compress(raw))
            return d
        except Exception as e:
            log(f"  retry {i + 1}/5 {ep}: {e}")
            time.sleep(5 * (i + 1))
    return None


def db():
    ROOT.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB)
    c.executescript("""
    create table if not exists matches(match_id integer primary key, cat_id int, cat text, tournament text, season_id int,
        ts int, home_id int, home text, away_id int, away text, winner text, sets_home int, sets_away int,
        periods text, status text, raw text);
    create table if not exists stats(match_id int, stat_id text, name text, home text, away text,
        primary key(match_id, stat_id));
    create table if not exists stats_done(match_id integer primary key, n int, fetched text);
    create table if not exists seasons(season_id integer primary key, cat_id int, n int, last_ts int, fetched text);
    """)
    return c


def team(t):
    return (t or {}).get("_id"), (t or {}).get("name")


def cmd_results(c):
    tree = get("config_tree_mini/41/0/5")
    cats = {x["_id"]: x for x in tree["doc"][0]["data"][0]["realcategories"]}
    now = time.time()
    for cid, cname in CATS.items():
        tours = cats.get(cid, {}).get("tournaments") or []
        seasons = {}
        for t in tours:
            for s in (t.get("seasonid"), t.get("currentseason")):
                if s:
                    seasons.setdefault(s, t.get("name"))
        log(f"=== {cname}: {len(tours)} tournaments, {len(seasons)} seasons")
        for i, (sid, tname) in enumerate(sorted(seasons.items()), 1):
            row = c.execute("select last_ts from seasons where season_id=?", (sid,)).fetchone()
            if row and row[0] and row[0] < now - 7 * 86400:
                continue
            d = get(f"stats_season_fixtures2/{sid}")
            if not d:
                continue
            data = d["doc"][0]["data"] if d.get("doc") else {}
            ms = data.get("matches") or [] if isinstance(data, dict) else []
            tnames = {str(k): v.get("name") for k, v in (data.get("tournaments") or {}).items()} if isinstance(data, dict) and isinstance(data.get("tournaments"), dict) else {}
            last = 0
            for m in ms:
                ts = int((m.get("time") or {}).get("uts") or 0)
                last = max(last, ts)
                hid, hn = team((m.get("teams") or {}).get("home"))
                aid, an = team((m.get("teams") or {}).get("away"))
                res = m.get("result") or {}
                status = "canceled" if m.get("canceled") else "walkover" if m.get("walkover") else \
                    "retired" if m.get("retired") else "finished" if res.get("winner") else "open"
                c.execute("insert or replace into matches values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                          (int(m["_id"]), cid, cname, tnames.get(str(m.get("_tid"))) or tname, sid, ts, hid, hn, aid, an,
                           res.get("winner"), res.get("home"), res.get("away"), json.dumps(m.get("periods")), status,
                           json.dumps(m)))
            c.execute("insert or replace into seasons values(?,?,?,?,?)", (sid, cid, len(ms), last, dt.datetime.now().isoformat()))
            c.commit()
            if i % 20 == 0:
                log(f"  {cname} {i}/{len(seasons)} seasons, matches in db: {c.execute('select count(*) from matches').fetchone()[0]}")
    log("results done: " + str(c.execute("select cat, count(*) from matches group by 1").fetchall()))


def cmd_stats(c, limit=None):
    todo = [r[0] for r in c.execute("""select match_id from matches where status in ('finished','retired')
        and match_id not in (select match_id from stats_done) order by ts desc""")]
    if limit:
        todo = todo[:limit]
    log(f"=== stats: {len(todo)} matches to fetch")
    for i, mid in enumerate(todo, 1):
        d = get(f"match_detailsextended/{mid}", CACHE / f"{mid}.json.gz")
        vals = ((d or {}).get("doc") or [{}])[0].get("data", {}).get("values") or {} if d else {}
        if d is None:
            continue
        for k, v in vals.items():
            val = v.get("value") or {}
            c.execute("insert or replace into stats values(?,?,?,?,?)", (mid, k, v.get("name"), str(val.get("home")), str(val.get("away"))))
        c.execute("insert or replace into stats_done values(?,?,?)", (mid, len(vals), dt.datetime.now().isoformat()))
        if i % 200 == 0:
            c.commit()
            log(f"  stats {i}/{len(todo)}")
    c.commit()
    log("stats done")


def cmd_status(c):
    for r in c.execute("""select cat, count(*), sum(status='finished'), min(date(ts,'unixepoch')), max(date(ts,'unixepoch')),
        sum(match_id in (select match_id from stats_done where n>0)) from matches group by 1"""):
        print(f"{r[0]:<10} matches {r[1]:>6} finished {r[2]:>6} {r[3]} -> {r[4]} | with serve stats {r[5]}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["results", "stats", "all", "status"])
    ap.add_argument("--limit", type=int)
    a = ap.parse_args()
    con = db()
    if a.cmd in ("results", "all"):
        cmd_results(con)
    if a.cmd in ("stats", "all"):
        cmd_stats(con, a.limit)
    if a.cmd == "status":
        cmd_status(con)
