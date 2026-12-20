"""Flashscore darts collector (DATA_GAPS B11). Free, no login.

Saves every match of the chosen PDC tournaments with per-player stats for the match and for every set:
average (3 darts), 180s, 140+, 100+, checkouts (made/attempts), checkouts 100+, highest checkout, legs won.
That covers SportyBet's darts markets: Total 180s (384), Home/Away total 180s (385/386), Most 180s (381),
180s handicap (383), 1st set total legs (372), total sets (314), highest checkout (1246/1248).

Where things go:
  raw responses  tracking/darts/cache_fs/dts7_{eventId}.json   (never edited)
  database       tracking/darts/darts_fs.db
                   darts_matches(event_id, tournament, edition, timestamp, home, away, home_score, away_score,
                                 home_id, away_id, has_stats)
                   darts_stats(event_id, stage_id, stage, side, stat, value, raw)   one row per stat per player
                   stage_id 74 = whole match, 17..21, 55, 56, 324.. = set 1, 2, 3 ...

How it works: the match list comes from the same Flashscore season feeds as flashscore_client.py; stats come from
the GraphQL `dts` query with providerId=7 (darts; football uses 101).

Usage (run from oddsportal_bt/):
  python collect_darts_fs.py editions                 # list every tournament edition that would be collected
  python collect_darts_fs.py probe                    # one match per World Championship edition: from which year are stats kept?
  python collect_darts_fs.py collect [--group tv|floor|euro|modus|all] [--from 2018] [--limit N]
  python collect_darts_fs.py status                   # counts per tournament and edition
Resumable: matches already saved with stats are skipped; raw responses are cached.
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
import time
from pathlib import Path

from flashscore_client import FLASHSCORE_GQL, FLASHSCORE_SITE, FlashscoreClient

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "tracking" / "darts"
CACHE = DATA / "cache_fs"
DB = DATA / "darts_fs.db"

# PDC televised majors: the events SportyBet lists most.
TV = [
    "world/pdc-world-championship", "world/premier-league", "world/world-matchplay", "world/world-grand-prix",
    "world/grand-slam", "world/players-championship-finals", "united-kingdom/uk-open",
    "europe/european-championship", "world/pdc-world-masters", "world/world-series-finals",
    "usa/us-darts-masters",
]
FLOOR = [f"world/players-championship-{i}" for i in range(1, 35)]   # Players Championship floor events (best of 11 legs)
MODUS = ["world/modus-super-series"]                                # near-daily event, very many matches
EURO_COUNTRIES = ["europe", "netherlands", "united-kingdom", "usa", "australia", "new-zealand", "bahrain",
                  "united-arab-emirates", "poland", "czech-republic", "denmark", "germany", "austria", "belgium"]
SKIP_WORDS = ("women", "youth", "seniors", "wdf", "exhibition", "qualifier", "rankings", "pairs", "teams", "adc-")

STAT_KEYS = {"points_avg": "avg", "darts_180s": "s180", "darts_140_plus": "s140", "darts_100_plus": "s100",
             "calculated_darts_checkouts": "checkouts", "darts_checkout_100_plus": "co100",
             "darts_checkouts_max": "co_max", "leg_won": "legs"}


def _db() -> sqlite3.Connection:
    DATA.mkdir(parents=True, exist_ok=True)
    CACHE.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB)
    con.executescript("""
    CREATE TABLE IF NOT EXISTS darts_matches(
        event_id TEXT PRIMARY KEY, tournament TEXT, edition TEXT, timestamp INTEGER,
        home TEXT, away TEXT, home_score INTEGER, away_score INTEGER, home_id TEXT, away_id TEXT, has_stats INTEGER);
    CREATE TABLE IF NOT EXISTS darts_stats(
        event_id TEXT, stage_id INTEGER, stage TEXT, side TEXT, stat TEXT, value TEXT, raw TEXT,
        PRIMARY KEY(event_id, stage_id, side, stat));
    CREATE INDEX IF NOT EXISTS idx_dm_tour ON darts_matches(tournament, edition);
    """)
    return con


def _stage_name(stage_id: int) -> str:
    order = [17, 18, 19, 20, 21, 55, 56] + list(range(324, 340))
    if stage_id == 74:
        return "match"
    return f"set{order.index(stage_id) + 1}" if stage_id in order else f"stage{stage_id}"


class DartsCollector:
    def __init__(self) -> None:
        self.fs = FlashscoreClient(cache_dir=CACHE, db_path=CACHE / "_unused_fs.db")
        self.con = _db()

    # ---------- discovery ----------
    def tournaments(self, group: str) -> list[str]:
        if group == "tv":
            return list(TV)
        if group == "floor":
            return list(FLOOR)
        if group == "modus":
            return list(MODUS)
        if group == "euro":
            found: set[str] = set()
            for c in EURO_COUNTRIES:
                try:
                    html = self.fs._get(f"{FLASHSCORE_SITE}/darts/{c}/").text
                except Exception:
                    continue
                for slug in re.findall(rf'href="/darts/({c}/[a-z0-9-]+)/"', html):
                    if not any(w in slug for w in SKIP_WORDS):
                        found.add(slug)
            return sorted(found - set(TV) - set(FLOOR) - set(MODUS))
        return self.tournaments("tv") + self.tournaments("floor") + self.tournaments("euro")

    def editions(self, slug: str) -> list[str]:
        """Past editions from the archive page, newest first, plus 'current'."""
        try:
            html = self.fs._get(f"{FLASHSCORE_SITE}/darts/{slug}/archive/").text
        except Exception as exc:
            print(f"WARN no archive for {slug}: {exc}", flush=True)
            return ["current"]
        html = html.replace("\\/", "/")  # archive links sit in embedded JSON with escaped slashes
        base = slug.split("/")[1]
        eds = re.findall(rf"/darts/{re.escape(slug.split('/')[0])}/{re.escape(base)}-(\d{{4}}(?:-\d{{4}})?)/", html)
        out, seen = [], set()
        for e in eds:
            if e not in seen:
                seen.add(e)
                out.append(e)
        return ["current"] + out

    # ---------- stats ----------
    def fetch_stats(self, event_id: str) -> dict | None:
        path = CACHE / f"dts7_{event_id}.json"
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
        r = self.fs._get(FLASHSCORE_GQL, params={"_hash": "dts", "eventId": event_id, "providerId": "7"})
        payload = r.json()
        entries = (((payload.get("data") or {}).get("findEventById") or {}).get("teamStats") or {}).get("entries") or []
        if entries:  # cache only finished, non-empty answers so empty ones get retried later
            path.write_text(json.dumps(payload), encoding="utf-8")
        return payload

    def save(self, m, tournament: str, edition: str, payload: dict | None) -> bool:
        entries = []
        if payload:
            entries = (((payload.get("data") or {}).get("findEventById") or {}).get("teamStats") or {}).get("entries") or []
        side_of = {m.home_pid: "home", m.away_pid: "away", m.home_id: "home", m.away_id: "away"}
        rows = []
        for e in entries:
            side = side_of.get(e.get("teamId"))
            if not side:
                continue
            sid = int(e.get("eventStageId") or 0)
            stat = STAT_KEYS.get(e.get("typeId"), e.get("typeId"))
            rows.append((m.event_id, sid, _stage_name(sid), side, stat, e.get("value"), e.get("rawValue")))
        has = 1 if rows else 0
        self.con.execute("INSERT OR REPLACE INTO darts_matches VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                         (m.event_id, tournament, edition, m.timestamp, m.home_team, m.away_team,
                          m.home_score, m.away_score, m.home_pid or m.home_id, m.away_pid or m.away_id, has))
        if rows:
            self.con.executemany("INSERT OR REPLACE INTO darts_stats VALUES (?,?,?,?,?,?,?)", rows)
        self.con.commit()
        return bool(has)

    def collect_edition(self, slug: str, edition: str, limit: int | None = None) -> tuple[int, int]:
        url = (f"{FLASHSCORE_SITE}/darts/{slug}/results/" if edition == "current"
               else f"{FLASHSCORE_SITE}/darts/{slug}-{edition}/results/")
        matches = self.fs.get_season_matches(url, sport="darts", league=slug, season=edition, max_pages=300)
        matches = [m for m in matches if m.home_score is not None]
        if limit:
            matches = matches[:limit]
        done = {r[0] for r in self.con.execute("SELECT event_id FROM darts_matches WHERE has_stats=1")}
        saved = with_stats = 0
        for m in matches:
            if m.event_id in done:
                continue
            try:
                payload = self.fetch_stats(m.event_id)
            except Exception as exc:
                print(f"  WARN {m.event_id}: {exc}", flush=True)
                payload = None
            with_stats += self.save(m, slug, edition, payload)
            saved += 1
        return saved, with_stats


def _year(edition: str) -> int:
    return 9999 if edition == "current" else int(edition[-4:])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("editions", "collect"):
        p = sub.add_parser(name)
        p.add_argument("--group", default="tv", choices=["tv", "floor", "euro", "modus", "all"])
        p.add_argument("--from", dest="from_year", type=int, default=2018, help="first edition year (end year) to keep")
        p.add_argument("--limit", type=int, default=None)
    sub.add_parser("probe")
    sub.add_parser("status")
    a = ap.parse_args()

    if a.cmd == "status":
        con = _db()
        for r in con.execute("SELECT tournament, edition, COUNT(*), SUM(has_stats) FROM darts_matches "
                             "GROUP BY 1,2 ORDER BY 1,2"):
            print(*r)
        print("total", con.execute("SELECT COUNT(*), SUM(has_stats) FROM darts_matches").fetchone())
        return

    c = DartsCollector()
    if a.cmd == "probe":
        for ed in c.editions("world/pdc-world-championship")[:12]:
            url = (f"{FLASHSCORE_SITE}/darts/world/pdc-world-championship-{ed}/results/" if ed != "current"
                   else f"{FLASHSCORE_SITE}/darts/world/pdc-world-championship/results/")
            ms = [m for m in c.fs.get_season_matches(url, sport="darts", max_pages=30) if m.home_score is not None]
            if not ms:
                print(ed, "no matches")
                continue
            p = c.fetch_stats(ms[-1].event_id)
            n = len((((p.get("data") or {}).get("findEventById") or {}).get("teamStats") or {}).get("entries") or [])
            print(f"{ed}: {len(ms)} matches, final {ms[-1].home_team} v {ms[-1].away_team}: {n} stat entries", flush=True)
        return

    t0 = time.time()
    for slug in c.tournaments(a.group):
        eds = [e for e in c.editions(slug) if _year(e) >= a.from_year]
        if a.cmd == "editions":
            print(slug, eds, flush=True)
            continue
        for ed in eds:
            for attempt in range(1, 4):  # Flashscore sometimes drops or times out a request: retry the edition
                try:
                    n, ok = c.collect_edition(slug, ed, a.limit)
                    print(f"DONE {slug} [{ed}]: +{n} matches, {ok} with stats ({(time.time()-t0)/60:.0f} min)", flush=True)
                    break
                except Exception as exc:
                    print(f"WARN {slug} [{ed}] attempt {attempt}/3: {exc}", flush=True)
                    time.sleep(30 * attempt)
    if a.cmd == "collect":
        print("ALL DONE", flush=True)


if __name__ == "__main__":
    sys.exit(main())
