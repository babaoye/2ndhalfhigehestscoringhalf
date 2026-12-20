"""B4 NHL Boxscores collector (official api-web.nhle.com -> tracking/nhl/nhl_boxscores.db).

Unlocks DATA_GAPS.md B4 markets:
  NHL player shots on goal, player saves, player points and assists, period totals.

Usage:
  python oddsportal_bt/collect_nhl_boxscores.py --seasons 20232024 20242025 20252026
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sqlite3
import time
from pathlib import Path
from typing import Any, Dict, List

import requests

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "tracking" / "nhl"
CACHE_DIR = OUT_DIR / "cache_boxscores"
DB_PATH = OUT_DIR / "nhl_boxscores.db"
NHL_API = "https://api-web.nhle.com/v1"


def init_db() -> sqlite3.Connection:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS games (
            game_id INTEGER PRIMARY KEY,
            season INTEGER,
            game_date TEXT,
            home_team TEXT,
            away_team TEXT,
            home_score INTEGER,
            away_score INTEGER,
            home_sog INTEGER,
            away_sog INTEGER,
            period_scores_json TEXT
        );
        CREATE TABLE IF NOT EXISTS skaters (
            game_id INTEGER,
            team TEXT,
            player_id INTEGER,
            name TEXT,
            position TEXT,
            goals INTEGER,
            assists INTEGER,
            points INTEGER,
            sog INTEGER,
            hits INTEGER,
            blocked_shots INTEGER,
            toi TEXT,
            PRIMARY KEY (game_id, player_id)
        );
        CREATE TABLE IF NOT EXISTS goalies (
            game_id INTEGER,
            team TEXT,
            player_id INTEGER,
            name TEXT,
            saves INTEGER,
            shots_against INTEGER,
            goals_against INTEGER,
            toi TEXT,
            PRIMARY KEY (game_id, player_id)
        );
        CREATE INDEX IF NOT EXISTS idx_nhl_season ON games(season, game_date);
        """
    )
    return con


def discover_season_game_ids(sess: requests.Session, season: int) -> List[int]:
    """Walk weekly `/schedule/{YYYY-MM-DD}` for a regular NHL season. Oct -> end of July, so late regular-season games
    (2021/22 ended 29 Apr; COVID 2020/21 ran Jan -> May, 2019/20 resumed in Aug for playoffs only) are not cut off;
    gameType == 2 keeps regular season only."""
    y1 = season // 10000
    start = dt.date(y1, 10, 1)
    end = min(dt.date(y1 + 1, 7, 31), dt.date.today())
    cur = start
    seen = set()
    ids: List[int] = []
    while cur <= end:
        r = sess.get(f"{NHL_API}/schedule/{cur.isoformat()}", timeout=20)
        if r.status_code == 200:
            data = r.json()
            for day in data.get("gameWeek") or []:
                for g in day.get("games") or []:
                    gid = g.get("id")
                    if (
                        gid
                        and gid not in seen
                        and g.get("gameType") == 2
                        and g.get("gameState") in ("OFF", "FINAL")
                    ):
                        seen.add(gid)
                        ids.append(int(gid))
        cur += dt.timedelta(days=7)
        time.sleep(0.15)
    return sorted(ids)


def ingest_boxscore(con: sqlite3.Connection, sess: requests.Session, gid: int, season: int) -> bool:
    cf = CACHE_DIR / f"box_{gid}.json"
    if cf.exists():
        d = json.loads(cf.read_text(encoding="utf-8"))
    else:
        r = sess.get(f"{NHL_API}/gamecenter/{gid}/boxscore", timeout=20)
        if r.status_code != 200:
            return False
        d = r.json()
        cf.write_text(json.dumps(d), encoding="utf-8")
        time.sleep(0.15)

    ht = d.get("homeTeam") or {}
    at = d.get("awayTeam") or {}
    h_abbr = ht.get("abbrev", "")
    a_abbr = at.get("abbrev", "")
    pbg = d.get("boxscore") or {}
    linescore = (d.get("summary") or {}).get("linescore") or {}

    con.execute(
        "INSERT OR REPLACE INTO games VALUES (?,?,?,?,?,?,?,?,?,?)",
        (
            gid,
            season,
            d.get("gameDate", ""),
            h_abbr,
            a_abbr,
            ht.get("score"),
            at.get("score"),
            ht.get("sog"),
            at.get("sog"),
            json.dumps(linescore.get("byPeriod") or []),
        ),
    )

    pstats = d.get("playerByGameStats") or pbg.get("playerByGameStats") or {}
    for side_key, abbr in (("homeTeam", h_abbr), ("awayTeam", a_abbr)):
        side = pstats.get(side_key) or {}
        for grp in ("forwards", "defense"):
            for p in side.get(grp) or []:
                pid = p.get("playerId")
                if not pid:
                    continue
                nm = (p.get("name") or {}).get("default", "")
                con.execute(
                    "INSERT OR REPLACE INTO skaters VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        gid,
                        abbr,
                        pid,
                        nm,
                        p.get("position", ""),
                        p.get("goals", 0),
                        p.get("assists", 0),
                        p.get("points", 0),
                        p.get("sog", 0),
                        p.get("hits", 0),
                        p.get("blockedShots", 0),
                        p.get("toi", ""),
                    ),
                )
        for g in side.get("goalies") or []:
            pid = g.get("playerId")
            if not pid:
                continue
            nm = (g.get("name") or {}).get("default", "")
            con.execute(
                "INSERT OR REPLACE INTO goalies VALUES (?,?,?,?,?,?,?,?)",
                (
                    gid,
                    abbr,
                    pid,
                    nm,
                    g.get("saves", 0),
                    g.get("shotsAgainst", 0),
                    g.get("goalsAgainst", 0),
                    g.get("toi", ""),
                ),
            )
    return True


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seasons", nargs="+", type=int, default=[20232024, 20242025, 20252026])
    args = ap.parse_args()

    con = init_db()
    sess = requests.Session()
    sess.headers.update({"User-Agent": "Mozilla/5.0"})
    done = {r[0] for r in con.execute("SELECT game_id FROM games")}

    for s in args.seasons:
        gids = discover_season_game_ids(sess, s)
        todo = [g for g in gids if g not in done]
        print(f"NHL {s}: {len(gids)} finished games, {len(todo)} to fetch", flush=True)
        added = 0
        for gid in todo:
            if ingest_boxscore(con, sess, gid, s):
                added += 1
                if added % 50 == 0 or added == len(todo):
                    con.commit()
                    print(f"  NHL {s}: {added}/{len(todo)} saved", flush=True)
        con.commit()
    print(f"DONE NHL -> {DB_PATH}", flush=True)


if __name__ == "__main__":
    main()
