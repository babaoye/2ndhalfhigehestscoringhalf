"""Flashscore multi-season collector & client for DATA_GAPS.md (free, no login).

Combines Flashscore's two public data layers:
1. Season archive & schedule feed (`global.flashscore.ninja/2/x/feed/tr_*` & `f_*`):
   - Discovers 100% of matches in any league & historical season (e.g. 2022/23 -> 2026/27)
   - Extracts eventId, timestamp, teams, FT score, 1H/2H scores
2. Per-match team statistics (Overall + 1st Half + 2nd Half):
   - Primary: `https://2.ds.lsapp.eu/pq_graphql?_hash=dts&eventId={id}&providerId=101`
     (includes goal kicks, throw-ins, offsides, 1H/2H/FT corners, 1H/2H/FT shots & SOT,
      shots inside/outside box, saves, cards, fouls, xG, xGOT, xA)
   - Historical fallback/merge: `https://global.flashscore.ninja/2/x/feed/df_st_1_{id}`
     (works on older seasons like 2022/23, 2023/24, 2024/25 with 1H/2H/FT corners,
      1H/2H/FT shots & SOT, throw-ins, offsides, saves, fouls, cards, free kicks, xG)

All raw responses are cached on disk (`oddsportal_bt/cache_fs/`) and normalized rows
are stored in SQLite (`oddsportal_bt/flashscore.db`) for fast walk-forward backtesting.

CLI examples:
  # List all matches in a league-season (e.g. Premier League 2023-2024)
  python oddsportal_bt/flashscore_client.py list --url https://www.flashscore.com/football/england/premier-league-2023-2024/results/

  # Collect stats for a league-season (resumable, cached)
  python oddsportal_bt/flashscore_client.py collect --league england/premier-league --seasons 2022-2023 2023-2024 2024-2025 2025-2026 current

  # Inspect a single match
  python oddsportal_bt/flashscore_client.py match --id OK3mBwWi
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import sqlite3
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests

logger = logging.getLogger("flashscore_client")

HERE = Path(__file__).resolve().parent
DEFAULT_CACHE_DIR = HERE / "cache_fs"
DEFAULT_DB_PATH = HERE / "flashscore.db"

FLASHSCORE_SITE = "https://www.flashscore.com"
FLASHSCORE_FEED = "https://global.flashscore.ninja/2/x/feed"
FLASHSCORE_GQL = "https://2.ds.lsapp.eu/pq_graphql"
DEFAULT_FSIGN = "SW9D1eZo"
DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)

SPORT_IDS = {
    "football": 1,
    "tennis": 2,
    "basketball": 3,
    "hockey": 4,
    "american-football": 5,
    "baseball": 6,
    "handball": 7,
    "rugby-union": 8,
    "volleyball": 12,
    "cricket": 13,
    "darts": 14,
}

BATCH1_LEAGUES = [
    "england/championship",
    "italy/serie-b",
    "spain/laliga2",
    "spain/laliga",
    "italy/serie-a",
    "netherlands/eredivisie",
    "england/premier-league",
    "germany/bundesliga",
    "turkey/super-lig",
    "portugal/liga-portugal",
    "germany/2-bundesliga",
    "greece/super-league",
]

BATCH2_LEAGUES = [
    "romania/superliga",
    "switzerland/super-league",
    "scotland/premiership",
    "japan/j1-league",
    "belgium/jupiler-pro-league",
    "norway/eliteserien",
    "france/ligue-1",
    "czech-republic/chance-liga",
    "poland/ekstraklasa",
    "denmark/superliga",
]

CALENDAR_YEAR_LEAGUES = {"japan/j1-league", "norway/eliteserien"}


# ---------------------------------------------------------------------------
# Normalized Data Model (Overall + 1st Half + 2nd Half)
# ---------------------------------------------------------------------------

def _to_int(v: Any) -> Optional[int]:
    if v is None or v == "":
        return None
    s = str(v).strip()
    if "/" in s:
        s = s.split("/", 1)[0].strip()
    s = s.rstrip("%")
    try:
        return int(float(s))
    except ValueError:
        return None


def _to_float(v: Any) -> Optional[float]:
    if v is None or v == "":
        return None
    s = str(v).strip().rstrip("%")
    try:
        return float(s)
    except ValueError:
        return None


@dataclass
class PeriodStats:
    xg: Optional[float] = None
    xgot: Optional[float] = None
    xa: Optional[float] = None
    shots: Optional[int] = None
    shots_on_target: Optional[int] = None
    shots_off_target: Optional[int] = None
    shots_blocked: Optional[int] = None
    shots_inside_box: Optional[int] = None
    shots_outside_box: Optional[int] = None
    corners: Optional[int] = None
    goal_kicks: Optional[int] = None
    throw_ins: Optional[int] = None
    free_kicks: Optional[int] = None
    offsides: Optional[int] = None
    saves: Optional[int] = None
    fouls: Optional[int] = None
    yellow_cards: Optional[int] = None
    red_cards: Optional[int] = None
    tackles: Optional[int] = None
    hit_woodwork: Optional[int] = None
    big_chances: Optional[int] = None
    possession: Optional[int] = None


@dataclass
class FSMatchRecord:
    event_id: str
    sport: str = "football"
    league: str = ""
    season: str = ""
    timestamp: Optional[int] = None
    home_team: str = ""
    away_team: str = ""
    home_id: Optional[str] = None
    away_id: Optional[str] = None
    home_score: Optional[int] = None
    away_score: Optional[int] = None
    home_ht: Optional[int] = None
    away_ht: Optional[int] = None
    home_2h: Optional[int] = None
    away_2h: Optional[int] = None
    # Participant ids under JA/JB: the ids used by the stats feed for darts (football keeps PX/PY above)
    home_pid: Optional[str] = None
    away_pid: Optional[str] = None
    stats_source: str = ""
    # Nested period stats (home & away for overall, 1h, 2h)
    home_ft: Optional[Dict[str, Any]] = None
    away_ft: Optional[Dict[str, Any]] = None
    home_1h: Optional[Dict[str, Any]] = None
    away_1h: Optional[Dict[str, Any]] = None
    home_2h_stats: Optional[Dict[str, Any]] = None
    away_2h_stats: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# ---------------------------------------------------------------------------
# Feed & GraphQL Parsers
# ---------------------------------------------------------------------------

def parse_delimited_feed_matches(feed_text: str, sport: str = "football", league: str = "", season: str = "") -> List[FSMatchRecord]:
    """Parse Flashscore's `~` / `¬` / `÷` delimited feed (`tr_*` or `f_*`) into match stubs."""
    matches: List[FSMatchRecord] = []
    seen = set()
    cur_league = league
    for rec in feed_text.split("~"):
        if not rec:
            continue
        kv: Dict[str, str] = {}
        for part in rec.split("¬"):
            if "÷" in part:
                k, v = part.split("÷", 1)
                kv[k] = v
        if "ZA" in kv and not league:
            cur_league = kv["ZA"]
        eid = kv.get("AA")
        if not eid or len(eid) != 8 or eid in seen:
            continue
        seen.add(eid)
        matches.append(
            FSMatchRecord(
                event_id=eid,
                sport=sport,
                league=cur_league,
                season=season,
                timestamp=_to_int(kv.get("AD")),
                home_team=kv.get("AE", ""),
                away_team=kv.get("AF", ""),
                home_id=kv.get("PX") or kv.get("JA"),
                away_id=kv.get("PY") or kv.get("JB"),
                home_score=_to_int(kv.get("AG")),
                away_score=_to_int(kv.get("AH")),
                home_ht=_to_int(kv.get("BA")),
                away_ht=_to_int(kv.get("BB")),
                home_2h=_to_int(kv.get("BC")),
                away_2h=_to_int(kv.get("BD")),
                home_pid=kv.get("JA"),
                away_pid=kv.get("JB"),
            )
        )
    return matches


# Mapping from GraphQL `typeId` -> PeriodStats field name
_GQL_STAT_MAP: Dict[str, Tuple[str, bool]] = {
    "expected_goals": ("xg", True),
    "xg_on_target": ("xgot", True),
    "expected_assists": ("xa", True),
    "goal_attempts": ("shots", False),
    "shots_on_goal": ("shots_on_target", False),
    "shots_off_goal": ("shots_off_target", False),
    "blocked_shots": ("shots_blocked", False),
    "shots_inside_box": ("shots_inside_box", False),
    "shots_outside_box": ("shots_outside_box", False),
    "corner_kicks": ("corners", False),
    "goal_kicks": ("goal_kicks", False),
    "throw_in": ("throw_ins", False),
    "throw_ins": ("throw_ins", False),
    "free_kicks": ("free_kicks", False),
    "offsides": ("offsides", False),
    "calculated_goalkeeper_saves": ("saves", False),
    "goalkeeper_saves": ("saves", False),
    "fouls": ("fouls", False),
    "yellow_cards": ("yellow_cards", False),
    "red_cards": ("red_cards", False),
    "total_tackles": ("tackles", False),
    "hit_woodwork": ("hit_woodwork", False),
    "big_chances": ("big_chances", False),
    "ball_possession": ("possession", False),
}

# Mapping from legacy `df_st_1` label (lowercased) -> PeriodStats field name
_LEGACY_STAT_MAP: Dict[str, Tuple[str, bool]] = {
    "expected goals (xg)": ("xg", True),
    "expected goals": ("xg", True),
    "xg on target (xgot)": ("xgot", True),
    "expected assists (xa)": ("xa", True),
    "total shots": ("shots", False),
    "goal attempts": ("shots", False),
    "shots on target": ("shots_on_target", False),
    "shots on goal": ("shots_on_target", False),
    "shots off target": ("shots_off_target", False),
    "shots off goal": ("shots_off_target", False),
    "blocked shots": ("shots_blocked", False),
    "shots inside box": ("shots_inside_box", False),
    "shots outside box": ("shots_outside_box", False),
    "corner kicks": ("corners", False),
    "goal kicks": ("goal_kicks", False),
    "throw ins": ("throw_ins", False),
    "throw-ins": ("throw_ins", False),
    "free kicks": ("free_kicks", False),
    "offsides": ("offsides", False),
    "goalkeeper saves": ("saves", False),
    "fouls": ("fouls", False),
    "yellow cards": ("yellow_cards", False),
    "red cards": ("red_cards", False),
    "tackles": ("tackles", False),
    "hit woodwork": ("hit_woodwork", False),
    "big chances": ("big_chances", False),
    "ball possession": ("possession", False),
}


def parse_gql_stats(
    payload: Dict[str, Any],
    home_team_id: Optional[str] = None,
    away_team_id: Optional[str] = None,
) -> Dict[str, Dict[str, Any]]:
    """Parse `2.ds.lsapp.eu/pq_graphql?_hash=dts` JSON into period dicts.

    Stage IDs observed on Flashscore football:
      74 = Full Match (Overall)
      12 = 1st Half
      13 = 2nd Half
    """
    entries = (
        ((payload.get("data") or {}).get("findEventById") or {}).get("teamStats") or {}
    ).get("entries") or []
    if not entries:
        return {}

    # Determine home/away team IDs in appearance order if not provided
    ordered_tids: List[str] = []
    for e in entries:
        tid = e.get("teamId")
        if tid and tid not in ordered_tids:
            ordered_tids.append(tid)
    if not home_team_id and len(ordered_tids) >= 1:
        home_team_id = ordered_tids[0]
    if not away_team_id and len(ordered_tids) >= 2:
        away_team_id = ordered_tids[1]

    stage_map = {74: "ft", 12: "1h", 13: "2h"}
    buckets: Dict[str, Tuple[PeriodStats, PeriodStats]] = {
        "ft": (PeriodStats(), PeriodStats()),
        "1h": (PeriodStats(), PeriodStats()),
        "2h": (PeriodStats(), PeriodStats()),
    }

    for e in entries:
        stage_key = stage_map.get(e.get("eventStageId"))
        if not stage_key:
            continue
        spec = _GQL_STAT_MAP.get(e.get("typeId", ""))
        if not spec:
            continue
        field_name, is_float = spec
        val_raw = e.get("rawValue") if e.get("rawValue") is not None else e.get("value")
        parsed = _to_float(val_raw) if is_float else _to_int(val_raw)
        if parsed is None:
            continue
        tid = e.get("teamId")
        if tid == home_team_id:
            setattr(buckets[stage_key][0], field_name, parsed)
        elif tid == away_team_id:
            setattr(buckets[stage_key][1], field_name, parsed)

    return {
        "home_ft": asdict(buckets["ft"][0]),
        "away_ft": asdict(buckets["ft"][1]),
        "home_1h": asdict(buckets["1h"][0]),
        "away_1h": asdict(buckets["1h"][1]),
        "home_2h": asdict(buckets["2h"][0]),
        "away_2h": asdict(buckets["2h"][1]),
    }


def parse_legacy_df_st(feed_text: str) -> Dict[str, Dict[str, Any]]:
    """Parse `global.flashscore.ninja/2/x/feed/df_st_1_{eventId}` into period dicts."""
    if not feed_text or "SE÷" not in feed_text:
        return {}

    stage_name_map = {"match": "ft", "1st half": "1h", "2nd half": "2h"}
    buckets: Dict[str, Tuple[PeriodStats, PeriodStats]] = {
        "ft": (PeriodStats(), PeriodStats()),
        "1h": (PeriodStats(), PeriodStats()),
        "2h": (PeriodStats(), PeriodStats()),
    }

    cur_stage: Optional[str] = None
    for rec in feed_text.split("~"):
        if not rec:
            continue
        kv: Dict[str, str] = {}
        for part in rec.split("¬"):
            if "÷" in part:
                k, v = part.split("÷", 1)
                kv[k] = v
        if "SE" in kv:
            cur_stage = stage_name_map.get(kv["SE"].strip().lower())
        if not cur_stage or "SG" not in kv:
            continue
        spec = _LEGACY_STAT_MAP.get(kv["SG"].strip().lower())
        if not spec:
            continue
        field_name, is_float = spec
        h_val = _to_float(kv.get("SH")) if is_float else _to_int(kv.get("SH"))
        a_val = _to_float(kv.get("SI")) if is_float else _to_int(kv.get("SI"))
        if h_val is not None:
            setattr(buckets[cur_stage][0], field_name, h_val)
        if a_val is not None:
            setattr(buckets[cur_stage][1], field_name, a_val)

    return {
        "home_ft": asdict(buckets["ft"][0]),
        "away_ft": asdict(buckets["ft"][1]),
        "home_1h": asdict(buckets["1h"][0]),
        "away_1h": asdict(buckets["1h"][1]),
        "home_2h": asdict(buckets["2h"][0]),
        "away_2h": asdict(buckets["2h"][1]),
    }


def _merge_period_dicts(primary: Dict[str, Any], fallback: Dict[str, Any]) -> Dict[str, Any]:
    if not primary:
        return dict(fallback)
    if not fallback:
        return dict(primary)
    out = dict(primary)
    for k, v in fallback.items():
        if out.get(k) is None and v is not None:
            out[k] = v
    return out


# ---------------------------------------------------------------------------
# Client & SQLite Store
# ---------------------------------------------------------------------------

class FlashscoreClient:
    """Polite, disk-cached Flashscore client for multi-season match stats."""

    def __init__(
        self,
        cache_dir: Path = DEFAULT_CACHE_DIR,
        db_path: Path = DEFAULT_DB_PATH,
        min_interval_sec: float = 0.45,
        timeout: int = 15,
        fsign: str = DEFAULT_FSIGN,
    ) -> None:
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = Path(db_path)
        self.min_interval_sec = min_interval_sec
        self.timeout = timeout
        self.fsign = fsign
        self._last_req = 0.0

        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": DEFAULT_UA,
                "Origin": FLASHSCORE_SITE,
                "Referer": f"{FLASHSCORE_SITE}/",
            }
        )
        self._init_db()

    def _init_db(self) -> None:
        with sqlite3.connect(self.db_path) as con:
            con.execute(
                """
                CREATE TABLE IF NOT EXISTS fs_matches (
                    event_id TEXT PRIMARY KEY,
                    sport TEXT,
                    league TEXT,
                    season TEXT,
                    timestamp INTEGER,
                    home_team TEXT,
                    away_team TEXT,
                    home_score INTEGER,
                    away_score INTEGER,
                    home_ht INTEGER,
                    away_ht INTEGER,
                    home_2h INTEGER,
                    away_2h INTEGER,
                    stats_source TEXT,
                    home_ft_json TEXT,
                    away_ft_json TEXT,
                    home_1h_json TEXT,
                    away_1h_json TEXT,
                    home_2h_json TEXT,
                    away_2h_json TEXT
                )
                """
            )
            con.execute("CREATE INDEX IF NOT EXISTS idx_fs_league_season ON fs_matches(league, season)")

    def _pace(self) -> None:
        elapsed = time.time() - self._last_req
        if elapsed < self.min_interval_sec:
            time.sleep(self.min_interval_sec - elapsed)
        self._last_req = time.time()

    def _get(self, url: str, *, params: Optional[Dict[str, Any]] = None, feed: bool = False) -> requests.Response:
        self._pace()
        headers = {"x-fsign": self.fsign} if feed else {}
        resp = self.session.get(url, params=params, headers=headers, timeout=self.timeout)
        resp.raise_for_status()
        return resp

    def get_season_matches(
        self,
        results_url: str,
        *,
        sport: str = "football",
        league: str = "",
        season: str = "",
        max_pages: int = 8,
    ) -> List[FSMatchRecord]:
        """Fetch ALL completed matches from a Flashscore league-season `/results/` URL.

        Extracts country_id (`ZB`), tournament_id, and season_id from the results HTML,
        then paginates `tr_{sportId}_{countryId}_{tournamentId}_{seasonId}_{page}_1_en_1`.
        """
        html = self._get(results_url).text
        embedded = parse_delimited_feed_matches(html, sport=sport, league=league, season=season)

        zb_m = re.search(r"ZB÷(\d+)¬", html)
        tid_m = re.search(r'"tournament_id"\s*:\s*"([A-Za-z0-9]+)"', html) or re.search(r"ZEE÷([A-Za-z0-9]+)¬", html)
        sid_m = re.search(r"season[A-Za-z_]*[\x22\x27]?\s*[:=]\s*[\x22\x27]?(\d{2,4})", html)

        if not (zb_m and tid_m and sid_m):
            return embedded

        sport_id = SPORT_IDS.get(sport, 1)
        country_id, tournament_id, season_id = zb_m.group(1), tid_m.group(1), sid_m.group(1)

        by_id: Dict[str, FSMatchRecord] = {m.event_id: m for m in embedded}
        for page in range(0, max_pages):
            feed_name = f"tr_{sport_id}_{country_id}_{tournament_id}_{season_id}_{page}_1_en_1"
            try:
                txt = self._get(f"{FLASHSCORE_FEED}/{feed_name}", feed=True).text
            except requests.HTTPError:
                break
            page_matches = parse_delimited_feed_matches(txt, sport=sport, league=league, season=season)
            if not page_matches:
                break
            added = 0
            for m in page_matches:
                if m.event_id not in by_id:
                    by_id[m.event_id] = m
                    added += 1
            if page > 0 and added == 0:
                break

        result = list(by_id.values())
        result.sort(key=lambda m: m.timestamp or 0)
        return result

    def fetch_match_stats(
        self,
        event_id: str,
        *,
        home_id: Optional[str] = None,
        away_id: Optional[str] = None,
        force_refresh: bool = False,
        use_gql: bool = True,
    ) -> Tuple[Dict[str, Dict[str, Any]], str]:
        """Fetch Overall + 1st Half + 2nd Half stats using GraphQL (`dts`) + legacy (`df_st_1`) merge."""
        gql_cache = self.cache_dir / f"dts_{event_id}.json"
        leg_cache = self.cache_dir / f"df_st_{event_id}.txt"

        gql_parsed: Dict[str, Dict[str, Any]] = {}
        if use_gql:
            if gql_cache.exists() and not force_refresh:
                gql_payload = json.loads(gql_cache.read_text(encoding="utf-8"))
            else:
                try:
                    gql_payload = self._get(
                        FLASHSCORE_GQL,
                        params={"_hash": "dts", "eventId": event_id, "providerId": "101"},
                    ).json()
                    gql_cache.write_text(json.dumps(gql_payload), encoding="utf-8")
                except Exception as exc:
                    logger.debug("GQL dts failed for %s: %s", event_id, exc)
                    gql_payload = {}

            if gql_payload:
                gql_parsed = parse_gql_stats(gql_payload, home_team_id=home_id, away_team_id=away_id)

        # If GraphQL returned empty (typical for seasons <= 2024/25) or is missing key fields, use df_st_1
        need_legacy = not gql_parsed or gql_parsed.get("home_ft", {}).get("corners") is None
        leg_parsed: Dict[str, Dict[str, Any]] = {}
        if need_legacy:
            if leg_cache.exists() and not force_refresh:
                leg_txt = leg_cache.read_text(encoding="utf-8")
            else:
                try:
                    leg_txt = self._get(f"{FLASHSCORE_FEED}/df_st_1_{event_id}", feed=True).text
                    leg_cache.write_text(leg_txt, encoding="utf-8")
                except Exception as exc:
                    logger.debug("Legacy df_st_1 failed for %s: %s", event_id, exc)
                    leg_txt = ""
            if leg_txt:
                leg_parsed = parse_legacy_df_st(leg_txt)

        if gql_parsed and leg_parsed:
            merged = {k: _merge_period_dicts(gql_parsed.get(k, {}), leg_parsed.get(k, {})) for k in ("home_ft", "away_ft", "home_1h", "away_1h", "home_2h", "away_2h")}
            return merged, "gql+df_st"
        if gql_parsed:
            return gql_parsed, "gql"
        if leg_parsed:
            return leg_parsed, "df_st"
        return {}, "none"

    def save_match(self, m: FSMatchRecord) -> None:
        with sqlite3.connect(self.db_path) as con:
            con.execute(
                """
                INSERT OR REPLACE INTO fs_matches VALUES (
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                )
                """,
                (
                    m.event_id,
                    m.sport,
                    m.league,
                    m.season,
                    m.timestamp,
                    m.home_team,
                    m.away_team,
                    m.home_score,
                    m.away_score,
                    m.home_ht,
                    m.away_ht,
                    m.home_2h,
                    m.away_2h,
                    m.stats_source,
                    json.dumps(m.home_ft) if m.home_ft else None,
                    json.dumps(m.away_ft) if m.away_ft else None,
                    json.dumps(m.home_1h) if m.home_1h else None,
                    json.dumps(m.away_1h) if m.away_1h else None,
                    json.dumps(m.home_2h_stats) if m.home_2h_stats else None,
                    json.dumps(m.away_2h_stats) if m.away_2h_stats else None,
                ),
            )

    def collect_season(
        self,
        league_slug: str,
        season: str,
        *,
        sport: str = "football",
        limit: Optional[int] = None,
    ) -> int:
        """Collect all matches + stats for a league-season and store in SQLite.

        `league_slug` example: `england/premier-league`
        `season` example: `2023-2024` or `current`
        """
        if season == "current":
            url = f"{FLASHSCORE_SITE}/{sport}/{league_slug}/results/"
        else:
            url = f"{FLASHSCORE_SITE}/{sport}/{league_slug}-{season}/results/"

        matches = self.get_season_matches(url, sport=sport, league=league_slug, season=season)
        if limit:
            matches = matches[:limit]

        with sqlite3.connect(self.db_path) as con:
            done_ids = {
                row[0]
                for row in con.execute(
                    "SELECT event_id FROM fs_matches WHERE stats_source != '' AND stats_source != 'none'"
                )
            }

        saved = 0
        total_todo = sum(1 for m in matches if m.event_id not in done_ids)
        use_gql = season == "current"
        for m in matches:
            if m.event_id in done_ids:
                continue
            stats, src = self.fetch_match_stats(
                m.event_id, home_id=m.home_id, away_id=m.away_id, use_gql=use_gql
            )
            m.stats_source = src
            if stats:
                m.home_ft = stats.get("home_ft")
                m.away_ft = stats.get("away_ft")
                m.home_1h = stats.get("home_1h")
                m.away_1h = stats.get("away_1h")
                m.home_2h_stats = stats.get("home_2h")
                m.away_2h_stats = stats.get("away_2h")
            self.save_match(m)
            saved += 1
            if saved % 50 == 0 or saved == total_todo:
                print(f"  [{league_slug} {season}] {saved}/{total_todo} saved (last={m.event_id}, src={src})", flush=True)
        return saved


def _seasons_for(league_slug: str, default_split: List[str]) -> List[str]:
    if league_slug in CALENDAR_YEAR_LEAGUES:
        return ["2022", "2023", "2024", "2025", "current"]
    return default_split


def _cli() -> None:
    ap = argparse.ArgumentParser(description="Flashscore multi-season stats collector")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_list = sub.add_parser("list", help="List all matches in a Flashscore results URL")
    p_list.add_argument("--url", required=True)

    p_match = sub.add_parser("match", help="Fetch and print stats for one eventId")
    p_match.add_argument("--id", required=True)

    p_col = sub.add_parser("collect", help="Collect match stats for a league across seasons")
    p_col.add_argument("--league", required=True, help="e.g. england/premier-league")
    p_col.add_argument("--seasons", nargs="+", required=True, help="e.g. 2022-2023 2023-2024 current")
    p_col.add_argument("--sport", default="football")
    p_col.add_argument("--limit", type=int, default=None)

    p_b1 = sub.add_parser("collect-batch1", help="Collect all 12 Batch 1 leagues across seasons (resumable)")
    p_b1.add_argument("--seasons", nargs="+", default=["2022-2023", "2023-2024", "2024-2025", "2025-2026", "current"])
    p_b1.add_argument("--limit", type=int, default=None)

    p_all = sub.add_parser("collect-all", help="Collect all 22 Batch 1 + Batch 2 leagues across 5 seasons (resumable)")
    p_all.add_argument("--seasons", nargs="+", default=["2022-2023", "2023-2024", "2024-2025", "2025-2026", "current"])
    p_all.add_argument("--limit", type=int, default=None)

    args = ap.parse_args()
    client = FlashscoreClient()

    if args.cmd == "list":
        ms = client.get_season_matches(args.url)
        print(f"Found {len(ms)} matches")
        for m in ms[:10]:
            print(f"  {m.event_id}  {m.home_team} {m.home_score}-{m.away_score} {m.away_team} (HT {m.home_ht}-{m.away_ht})")
    elif args.cmd == "match":
        stats, src = client.fetch_match_stats(args.id)
        print(json.dumps({"event_id": args.id, "source": src, "stats": stats}, indent=2))
    elif args.cmd == "collect":
        for s in args.seasons:
            n = client.collect_season(args.league, s, sport=args.sport, limit=args.limit)
            print(f"{args.league} [{s}]: saved {n} matches -> {client.db_path}", flush=True)
    elif args.cmd in ("collect-batch1", "collect-all"):
        leagues = BATCH1_LEAGUES if args.cmd == "collect-batch1" else (BATCH1_LEAGUES + BATCH2_LEAGUES)
        for lg in leagues:
            for s in _seasons_for(lg, args.seasons):
                try:
                    n = client.collect_season(lg, s, sport="football", limit=args.limit)
                    print(f"DONE {lg} [{s}]: +{n} matches -> {client.db_path}", flush=True)
                except Exception as exc:
                    print(f"WARN {lg} [{s}]: {exc}", flush=True)
        print("ALL REQUESTED LEAGUES COMPLETE!", flush=True)


if __name__ == "__main__":
    _cli()
