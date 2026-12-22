"""Flashscore collector for every SportyBet sport we lacked history for (free, no login).

Sports: table tennis, basketball, ice hockey, volleyball, handball, baseball, futsal, rugby union, snooker, tennis.
For each competition SportyBet lists (read from tracking/sportybet_archive/2026-12-*/HHMM_<sport>.jsonl.gz) it
finds the Flashscore tournament, then saves every result of the last seasons with period / set scores.

Where things go:
  tracking/fs_sports/comp_map.json      SportyBet competition -> Flashscore tournament (or why it was not found)
  tracking/fs_sports/fs_sports.db       matches, stats, seasons (see _db())
  tracking/fs_sports/cache/<sport>/     raw responses, gzipped, never edited
  oddsportal_bt/fs_sports_log.txt       log

How the feed works (verified 20 Dec 2026):
  * League list per country/category: https://www.flashscore.com/x/req/m_{sportId}_{categoryId}
    (MN name, MU url, MTI template id); categories come from the sport page (MC, MCN, ML).
  * Seasons: /{sport}/{country}/{league}/archive/  ({"name": "DEL 2023/2024", "url": ...}).
  * Results: the season's /results/ page embeds the first matches plus seasonId and allEventsCount; the rest come
    from feed tr_{sportId}_{ZB}_{tournamentId}_{seasonId}_{page}_1_en_1 (page 1, 2, ... until empty).
  * One record per match: AA id, AD start (unix), AB 3 = finished, AC detailed status, AE/AF home/away,
    AG/AH final score (sets / frames won in set sports), AT/AU score without shoot-out/penalties,
    period pairs BA/BB, BC/BD, BE/BF ... (quarters, periods, sets, innings), tie-breaks DA/DB, DC/DD ...
  * Team stats: 2.ds.lsapp.eu/pq_graphql?_hash=dts&eventId=..&providerId=7 (basketball, hockey, tennis).

Usage (run from oddsportal_bt/):
  python collect_fs_sports.py map [--sport X]            # build comp_map.json
  python collect_fs_sports.py collect --sport X [--comp SUBSTR] [--from 2022]   # resumable
  python collect_fs_sports.py collect-all                # every sport in priority order
  python collect_fs_sports.py stats --sport X [--from 2024] [--limit N]         # per-match team stats
  python collect_fs_sports.py status
  python collect_fs_sports.py verify --sport X [--n 10]  # random matches: periods vs final, raw feed text
Past seasons are cached and marked done; the current season is re-read each run.
"""
from __future__ import annotations

import argparse
import datetime as dt
import difflib
import glob
import gzip
import json
import random
import re
import sqlite3
import sys
import time
import unicodedata
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = ROOT / "tracking" / "fs_sports"
CACHE = DATA / "cache"
DB = DATA / "fs_sports.db"
MAP = DATA / "comp_map.json"
LOG = HERE / "fs_sports_log.txt"
SB_ARCHIVE = ROOT / "tracking" / "sportybet_archive"

SITE = "https://www.flashscore.com"
FEED = "https://global.flashscore.ninja/2/x/feed"
GQL = "https://2.ds.lsapp.eu/pq_graphql"
FSIGN = "SW9D1eZo"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"

# key = SportyBet archive name; fs = Flashscore url slug; id = Flashscore sport id; kind = how the final score is made
SPORTS = {
    "table-tennis": dict(fs="table-tennis", id=25, kind="sets", stats=False, from_year=2020),
    "basketball": dict(fs="basketball", id=3, kind="sum", stats=True, from_year=2022),
    "ice-hockey": dict(fs="hockey", id=4, kind="sum", stats=True, from_year=2022),
    "volleyball": dict(fs="volleyball", id=12, kind="sets", stats=False, from_year=2022),
    "handball": dict(fs="handball", id=7, kind="sum", stats=False, from_year=2022),
    "baseball": dict(fs="baseball", id=6, kind="sum", stats=False, from_year=2022),
    "futsal": dict(fs="futsal", id=11, kind="sum", stats=False, from_year=2022),
    "rugby": dict(fs="rugby-union", id=8, kind="sum", stats=False, from_year=2022),
    "snooker": dict(fs="snooker", id=15, kind="frames", stats=False, from_year=2022),
    "tennis": dict(fs="tennis", id=2, kind="sets", stats=True, from_year=2023),
}
ORDER = ["table-tennis", "basketball", "ice-hockey", "volleyball", "handball", "baseball", "futsal", "rugby",
         "snooker", "tennis"]

# Tennis is collected by whole category (SportyBet's weekly events change every week).
TENNIS_CATS = {  # categoryId: url slug  (from the /tennis/ page rawData)
    5729: "challenger-men-singles", 5730: "challenger-women-singles", 5725: "wta-singles", 5724: "atp-singles",
}
TENNIS_ITF = ["itf-men-singles", "itf-women-singles"]  # ids looked up at run time

PAIRS = [("BA", "BB"), ("BC", "BD"), ("BE", "BF"), ("BG", "BH"), ("BI", "BJ"), ("BK", "BL"), ("BM", "BN"),
         ("BO", "BP"), ("BQ", "BR"), ("BS", "BT"), ("BU", "BV")]
TB_PAIRS = [("DA", "DB"), ("DC", "DD"), ("DE", "DF"), ("DG", "DH"), ("DI", "DJ")]

# Flashscore AC (detailed status) codes, checked against matches by hand (see `verify`).
STATUS = {"3": "finished", "10": "after_ot", "11": "after_pens_or_shootout", "4": "postponed", "5": "cancelled",
          "8": "retired", "9": "walkover", "54": "awarded", "36": "interrupted", "37": "abandoned",
          "43": "delayed", "1": "scheduled"}

COUNTRY_ALIAS = {"Czechia": "Czech Republic", "Turkiye": "Turkey", "Republic of Korea": "South Korea",
                 "Chinese Taipei": "Taiwan", "Rugby Union": "", "International": ""}

# SportyBet name -> Flashscore path, where the automatic matcher is wrong or cannot decide (checked by hand).
OVERRIDES = {
    # 2026-12-22: SportyBet names that differ from Flashscore's (picked from the fuzzy candidates by hand)
    ("handball", "France - LNH Starligue"): "/handball/france/starligue/",
    ("handball", "France - LNH Proligue"): "/handball/france/proligue/",
    ("handball", "Denmark - Herreligaen"): "/handball/denmark/herre-handbold-ligaen/",
    ("handball", "Russia - Super League, Women"): "/handball/russia/superleague-women/",
    ("handball", "Sweden - Elitserien Women"): "/handball/sweden/handbollsligan-women/",
    ("volleyball", "Poland - 1. Liga"): "/volleyball/poland/tauron-i-liga/",
    ("volleyball", "Russia - Superliga, Women"): "/volleyball/russia/superleague-women/",
    ("volleyball", "USA - LOVB Pro, Women"): "/volleyball/usa/lovb-women/",
    ("volleyball", "Republic of Korea - V League, Women"): "/volleyball/south-korea/volleyball-league-women/",
    ("table-tennis", "Ukraine - Setka Cup"): "/table-tennis/others-men/setka-cup/",
    ("table-tennis", "Czech Republic - Setka Cup"): "/table-tennis/others-men/setka-cup/",
    ("table-tennis", "Moldova - Setka Cup"): "/table-tennis/others-men/setka-cup/",
    ("table-tennis", "International - TT Cup"): "/table-tennis/others-men/tt-cup/",
    ("table-tennis", "Czechia - Czech Liga Pro"): "/table-tennis/others-men/liga-pro-cz/",
    ("table-tennis", "International - TT Elite Series"): None,
    # basketball
    ("basketball", "Italy - Serie A"): "/basketball/italy/lega-a/",
    ("basketball", "Italy - Serie B"): None,
    ("basketball", "Spain - Liga ACB"): "/basketball/spain/acb/",
    ("basketball", "Italy - A1 Women"): "/basketball/italy/serie-a1-women/",
    ("basketball", "Germany - Pro B"): "/basketball/germany/pro-b/",
    ("basketball", "England - SLB"): "/basketball/united-kingdom/slb/",
    ("basketball", "International - Liga ABA"): "/basketball/europe/admiralbet-aba-league/",
    ("basketball", "Bosnia and Herzegovina - 1st Division"): "/basketball/bosnia-and-herzegovina/prvenstvo-bih/",
    ("basketball", "France - LNB Elite"): "/basketball/france/lnb/",
    ("basketball", "International - United League"): "/basketball/russia/vtb-united-league/",
    ("basketball", "Serbia - KLS"): "/basketball/serbia/first-league/",
    ("basketball", "Austria - Cup"): "/basketball/austria/austria-cup/",
    ("basketball", "Poland - PLK"): "/basketball/poland/basket-liga/",
    ("basketball", "Portugal - Campeonato Nacional Liga Feminina"): "/basketball/portugal/lfb-women/",
    ("basketball", "International - Estonian-Latvian League"): "/basketball/europe/latvian-estonian-league/",
    ("basketball", "Greece - Basketball League"): "/basketball/greece/basket-league/",
    ("basketball", "Turkiye - Super Lig, Women"): "/basketball/turkey/kbsl-women/",
    ("basketball", "Germany - 1. DBBL"): "/basketball/germany/dbbl-women/",
    ("basketball", "Finland - 1 Division"): "/basketball/finland/i-divisioona-a/",
    ("basketball", "Switzerland - NLB"): None,
    ("basketball", "Japan - W League Premier"): "/basketball/japan/w-league-women/",
    ("basketball", "Italy - Serie A2, Women"): "/basketball/italy/serie-a2-women-gr-a/",
    ("basketball", "Argentina - Liga Argentina"): None,
    ("basketball", "Argentina - LNB"): "/basketball/argentina/liga-a/",
    ("basketball", "Greece - Womens Basketball League 1"): "/basketball/greece/wbl1-women/",
    ("basketball", "Romania - Liga Nationala"): "/basketball/romania/divizia-a/",
    ("basketball", "Belgium - Top Division 1"): None,
    ("basketball", "China - NBL"): None,
    ("basketball", "France - U21 Espoirs Elite"): "/basketball/france/espoirs-u21/",
    # ice hockey
    ("ice-hockey", "Germany - DEL 2"): "/hockey/germany/del2/",
    ("ice-hockey", "Slovakia - Extraliga"): "/hockey/slovakia/tipsport-liga/",
    ("ice-hockey", "Poland - Polska Hokej Liga"): "/hockey/poland/polish-hockey-league/",
    ("ice-hockey", "Belarus - Extraliga"): "/hockey/belarus/extraleague/",
    ("ice-hockey", "England - Elite League"): "/hockey/united-kingdom/elite-league/",
    ("ice-hockey", "International - Erste Liga"): "/hockey/hungary/erste-liga/",
    ("ice-hockey", "Slovakia - U20 Extraliga Juniorov"): None,
    ("ice-hockey", "Kazakhstan - Pro Hockey League"): "/hockey/kazakhstan/championship/",
    ("ice-hockey", "Finland - Auroraliiga"): "/hockey/finland/auroraliiga-women/",
    ("ice-hockey", "Austria - U20i League"): None,
    ("ice-hockey", "Latvia - Latvian Hockey League"): "/hockey/latvia/optibet-hokeja-liga/",
    ("ice-hockey", "Denmark - Superisligaen"): "/hockey/denmark/metal-ligaen/",
    ("ice-hockey", "International - U20 Friendly Games"): None,
    ("ice-hockey", "Sweden - U20 Nationell"): "/hockey/sweden/superelit-u20/",
    # volleyball
    ("volleyball", "Portugal - Campeonato Nacional, Women"): "/volleyball/portugal/1-divisao-women/",
    ("volleyball", "Portugal - Liga A1"): "/volleyball/portugal/campeonato-nacional/",
    ("volleyball", "Russia - Superliga"): "/volleyball/russia/superleague/",
    ("volleyball", "Germany - 1st Bundesliga"): "/volleyball/germany/1-bundesliga/",
    ("volleyball", "International - FIVB Club World Championships"): "/volleyball/world/club-world-championship/",
    ("volleyball", "Austria - Volley League"): "/volleyball/austria/avl/",
    ("volleyball", "Germany - 2. Bundesliga, Women"): "/volleyball/germany/2-bundesliga-pro-women/",
    ("volleyball", "Poland - Liga Siatkowki, Women"): "/volleyball/poland/tauron-liga-women/",
    ("volleyball", "Spain - Superliga 2, Women"): None,
    ("volleyball", "Poland - Liga Siatkowki"): "/volleyball/poland/tauron-liga/",
    ("volleyball", "Russia - Pro League"): None,
    ("volleyball", "Chinese Taipei - TPVL"): None,
    ("volleyball", "Chinese Taipei - TVL"): None,
    ("volleyball", "Peru - Liga Peruana, Women"): "/volleyball/peru/lnsv-women/",
    ("volleyball", "Greece - A1, Women"): "/volleyball/greece/volley-league-women/",
    ("volleyball", "Romania - Cupa Romaniei, Women"): "/volleyball/romania/romanian-cup-women/",
    ("volleyball", "Switzerland - Nationalliga A, Women"): "/volleyball/switzerland/nla-women/",
    ("volleyball", "Israel - Premier League, Women"): None,
    ("volleyball", "Russia - Super Cup, Women"): None,
    ("volleyball", "Austria - Volley League 2"): "/volleyball/austria/2-bundesliga/",
    ("volleyball", "Austria - Volley League, Women"): "/volleyball/austria/avl-women/",
    ("volleyball", "International - Baltic Volleyball League"): "/volleyball/europe/baltic-league/",
    ("volleyball", "Belgium - Liga Heren"): "/volleyball/belgium/volley-league/",
    ("volleyball", "Belgium - Liga Dames, Women"): "/volleyball/belgium/volley-league-women/",
    ("volleyball", "USA - NCAA Division I, National Championship, Women"): None,
    ("volleyball", "Republic of Korea - V League"): "/volleyball/south-korea/volleyball-league/",
    ("volleyball", "Bulgaria - Super League"): "/volleyball/bulgaria/superliga/",
    # handball
    ("handball", "Germany - 2. HBL"): "/handball/germany/2-bundesliga/",
    ("handball", "International - European Championship Women"): "/handball/europe/ehf-euro-women/",
    ("handball", "Russia - Superliga"): "/handball/russia/superleague/",
    ("handball", "Portugal - 1a Divisao"): "/handball/portugal/andebol-1/",
    ("handball", "Greece - Greece Cup"): "/handball/greece/greek-cup/",
    ("handball", "Hungary - NB I/B"): None,
    # baseball / futsal / rugby
    ("baseball", "Mexico - Liga Mexicana del Pacifico"): "/baseball/mexico/lmp/",
    ("futsal", "Portugal - 1a Divisao"): "/futsal/portugal/liga-placard/",
    ("futsal", "Spain - Liga Prime"): "/futsal/spain/liga-nacional/",
    ("futsal", "Czechia - 1st Liga"): "/futsal/czech-republic/1-futsal-liga/",
    ("rugby", "Rugby Union - League One, Division 1"): "/rugby-union/japan/league-one/",
    ("rugby", "Rugby Union - English Premiership"): "/rugby-union/england/premiership-rugby/",
    ("rugby", "Rugby Union - English Premiership, Women"): "/rugby-union/england/premiership-women/",
    ("rugby", "Rugby Union - Top 14"): "/rugby-union/france/top-14/",
    ("rugby", "Rugby Union - RFU Championship"): "/rugby-union/england/championship-rugby/",
    ("rugby", "Rugby Union - Super Rygbi Cymru"): "/rugby-union/wales/super-rygbi-cymru/",
    ("snooker", "International - Scottish Open"): "/snooker/scotland/scottish-open/",
}
EXTRA = {  # extra Flashscore tournaments worth keeping with a SportyBet one
    "table-tennis": ["/table-tennis/others-women/setka-cup/", "/table-tennis/others-women/tt-cup/"],
    "basketball": ["/basketball/italy/serie-a2-women-gr-b/"],
    "volleyball": ["/volleyball/germany/2-bundesliga-north-women/", "/volleyball/germany/2-bundesliga-south-women/"],
    "rugby": ["/rugby-union/world/united-rugby-championship/", "/rugby-union/europe/european-rugby-champions-cup/",
              "/rugby-union/europe/european-rugby-challenge-cup/", "/rugby-union/world/super-rugby/",
              "/rugby-union/europe/six-nations/"],
}


def log(msg: str) -> None:
    line = f"{dt.datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


# ------------------------------------------------------------------ http
class Http:
    def __init__(self, interval: float = 1.0) -> None:
        self.s = requests.Session()
        self.s.headers.update({"User-Agent": UA, "Origin": SITE, "Referer": SITE + "/",
                               "Accept-Encoding": "gzip, deflate"})
        self.interval = interval
        self.last = 0.0
        self.n = 0

    def get(self, url: str, *, params=None, feed=False, cache: Path | None = None, refresh=False) -> str | None:
        """Text of url (None on 404 / empty). Cached gz when cache given and not refresh."""
        if cache is not None and cache.exists() and not refresh:
            return gzip.decompress(cache.read_bytes()).decode("utf-8")
        headers = {"x-fsign": FSIGN} if feed else {}
        for attempt in range(5):
            wait = self.interval - (time.time() - self.last)
            if wait > 0:
                time.sleep(wait)
            self.last = time.time()
            self.n += 1
            try:
                r = self.s.get(url, params=params, headers=headers, timeout=30)
            except requests.RequestException as exc:
                log(f"  retry {attempt+1}/5 {url}: {exc}")
                time.sleep(10 * 2 ** attempt)
                continue
            if r.status_code == 404:
                return None
            if r.status_code in (429, 500, 502, 503, 504, 403):
                log(f"  retry {attempt+1}/5 {url}: HTTP {r.status_code}")
                time.sleep(15 * 2 ** attempt)
                continue
            r.raise_for_status()
            txt = r.content.decode("utf-8", "replace")
            if "404_page" in txt[:8000] and "<html" in txt[:200].lower():
                return None
            if cache is not None and txt:
                cache.parent.mkdir(parents=True, exist_ok=True)
                cache.write_bytes(gzip.compress(txt.encode("utf-8")))
            return txt
        raise RuntimeError(f"gave up after 5 tries: {url}")


def _safe(path: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", path.strip("/"))


# ------------------------------------------------------------------ db
def _db() -> sqlite3.Connection:
    DATA.mkdir(parents=True, exist_ok=True)
    CACHE.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB, timeout=60)
    con.executescript("""
    CREATE TABLE IF NOT EXISTS matches(
        event_id TEXT PRIMARY KEY, sport TEXT, comp TEXT, comp_name TEXT, stage TEXT, season TEXT, ts INTEGER,
        home TEXT, away TEXT, home_id TEXT, away_id TEXT, home_pid TEXT, away_pid TEXT,
        home_score INTEGER, away_score INTEGER, home_reg INTEGER, away_reg INTEGER,
        periods TEXT, tiebreaks TEXT, ab TEXT, ac TEXT, status TEXT, winner TEXT, raw TEXT);
    CREATE INDEX IF NOT EXISTS ix_m_sport ON matches(sport, comp, season);
    CREATE TABLE IF NOT EXISTS seasons(
        sport TEXT, comp TEXT, season TEXT, url TEXT, n_feed INTEGER, all_count INTEGER, pages INTEGER,
        done INTEGER, updated TEXT, PRIMARY KEY(sport, comp, season));
    CREATE TABLE IF NOT EXISTS stats(
        event_id TEXT, stage_id INTEGER, side TEXT, stat TEXT, value TEXT, raw TEXT,
        PRIMARY KEY(event_id, stage_id, side, stat));
    CREATE TABLE IF NOT EXISTS stats_done(event_id TEXT PRIMARY KEY, n INTEGER, provider TEXT, fetched TEXT);
    """)
    return con


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _num(v):
    if v is None or v == "":
        return None
    i = _int(v)
    return i if i is not None else v  # baseball 'X' (home side did not bat)


def parse_records(text: str):
    """Yield (stage_name, kv, raw_record) for each match record in a delimited feed / results page."""
    stage = ""
    for rec in text.split("~"):
        if rec.startswith("ZA÷"):
            m = re.match(r"ZA÷([^¬]*)", rec)
            stage = m.group(1) if m else ""
            continue
        if not rec.startswith("AA÷"):
            continue
        rec = rec.split("`", 1)[0]  # end of the embedded JS string on results pages
        kv = {}
        for part in rec.split("¬"):
            if "÷" in part:
                k, v = part.split("÷", 1)
                kv.setdefault(k, v)
        if len(kv.get("AA", "")) == 8:
            yield stage, kv, rec


def match_row(sport: str, comp: str, comp_name: str, season: str, stage: str, kv: dict, raw: str) -> tuple:
    periods = []
    for h, a in PAIRS:
        if h in kv or a in kv:
            periods.append([_num(kv.get(h)), _num(kv.get(a))])
    while periods and periods[-1] == [None, None]:
        periods.pop()
    tbs = []
    for i, (h, a) in enumerate(TB_PAIRS):
        if h in kv or a in kv:
            tbs.append([i + 1, _int(kv.get(h)), _int(kv.get(a))])
    ac = kv.get("AC", "")
    winner = {"1": "home", "2": "away"}.get(kv.get("AS", ""), "")
    return (kv["AA"], sport, comp, comp_name, stage, season, _int(kv.get("AD")), kv.get("AE", ""), kv.get("AF", ""),
            kv.get("PX"), kv.get("PY"), kv.get("JA"), kv.get("JB"),
            _int(kv.get("AG")), _int(kv.get("AH")), _int(kv.get("AT")), _int(kv.get("AU")),
            json.dumps(periods), json.dumps(tbs) if tbs else None, kv.get("AB", ""), ac,
            STATUS.get(ac, f"code_{ac}"), winner, raw)


# ------------------------------------------------------------------ sportybet competitions
def sportybet_comps() -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    for f in sorted(glob.glob(str(SB_ARCHIVE / "2026-12-*" / "*.jsonl.gz"))):
        sp = Path(f).name.split("_", 1)[1].replace(".jsonl.gz", "")
        if sp not in SPORTS:
            continue
        with gzip.open(f, "rt", encoding="utf-8") as fh:
            for line in fh:
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                t = d.get("tour") or ""
                out.setdefault(sp, {})
                out[sp][t] = out[sp].get(t, 0) + 1
    return out


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\b(regular season|women|womens|woman)\b", " ", s)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return " ".join(s.split())


class Collector:
    def __init__(self, interval: float = 1.0) -> None:
        self.http = Http(interval)
        self.con = _db()

    # ---------- discovery ----------
    def categories(self, sport: str) -> list[dict]:
        cfg = SPORTS[sport]
        html = self.http.get(f"{SITE}/{cfg['fs']}/", cache=CACHE / sport / "sport_page.html.gz") or ""
        html = html.replace("\\/", "/")
        cats = []
        for mc, name, url in re.findall(r'\{"MC":(\d+),"MCN":"([^"]+)","ML":"([^"]+)"', html):
            cats.append({"id": int(mc), "name": name, "url": url})
        return cats

    def templates(self, sport: str, cat_id: int) -> list[dict]:
        cfg = SPORTS[sport]
        txt = self.http.get(f"{SITE}/x/req/m_{cfg['id']}_{cat_id}",
                            cache=CACHE / sport / "menus" / f"m_{cfg['id']}_{cat_id}.txt.gz") or ""
        cat_url = ""
        out = []
        for rec in txt.split("~"):
            kv = dict(p.split("÷", 1) for p in rec.split("¬") if "÷" in p)
            if "ML" in kv:
                cat_url = kv["ML"]
            if "MN" in kv and "MU" in kv:
                out.append({"name": kv["MN"], "path": f"/{cfg['fs']}/{cat_url}/{kv['MU']}/", "tid": kv.get("MTI")})
        return out

    def search(self, sport: str, q: str) -> list[dict]:
        cfg = SPORTS[sport]
        txt = self.http.get("https://s.livesport.services/api/v2/search/",
                            params={"q": q, "lang-id": 1, "type-ids": 1, "project-id": 2, "project-type-id": 1,
                                    "sport-ids": cfg["id"]})
        try:
            return json.loads(txt or "[]")
        except ValueError:
            return []

    def map_sport(self, sport: str, comps: dict[str, int]) -> list[dict]:
        cats = self.categories(sport)
        by_name = {c["name"].lower(): c for c in cats}
        rows = []
        for tour, n in sorted(comps.items(), key=lambda x: -x[1]):
            row = {"sport": sport, "sportybet": tour, "sb_events": n, "fs_path": None, "fs_name": None,
                   "score": None, "how": None, "note": ""}
            if (sport, tour) in OVERRIDES:
                row["fs_path"] = OVERRIDES[(sport, tour)]
                row["how"] = "override"
                if row["fs_path"] is None:
                    row["note"] = "not on Flashscore (checked by hand)"
                rows.append(row)
                continue
            if sport == "tennis":
                rows.append(self._map_tennis(row))
                continue
            country, _, name = tour.partition(" - ")
            if not name:
                country, name = "", tour
            women = bool(re.search(r"\bwomen|\bwomens|feminin|dames|femenina|\bWBL\b|WCBA|WKBL|DBBL|LFB|SDHL|PWHL|"
                                   r"TKBL|W League|Sultanlar|A1 Women", tour, re.I))
            country = COUNTRY_ALIAS.get(country, country)
            pool = []
            cand_cats = [by_name[country.lower()]] if country and country.lower() in by_name else []
            if not cand_cats:  # International / unknown country: World + Europe + every region
                cand_cats = [c for c in cats if c["name"] in ("World", "Europe", "Asia", "Africa", "South America",
                                                              "North & Central America", "Australia & Oceania")]
            for c in cand_cats:
                for t in self.templates(sport, c["id"]):
                    pool.append((c["name"], t))
            nq = _norm(name)
            scored = []
            for cname, t in pool:
                tw = bool(re.search(r"women", t["name"], re.I))
                if tw != women:
                    continue
                nt = _norm(t["name"])
                sc = 2.0 if nq == nt else difflib.SequenceMatcher(None, nq, nt).ratio()
                scored.append((sc, cname, t))
            scored.sort(key=lambda x: -x[0])
            best = scored[0] if scored else None
            row["candidates"] = [f"{c}: {t['name']} {t['path']} {sc:.2f}" for sc, c, t in scored[:4]]
            if best and best[0] >= 2.0 and not (len(scored) > 1 and scored[1][0] >= 2.0):
                row.update(fs_path=best[2]["path"], fs_name=f"{best[1]}: {best[2]['name']}", score=round(best[0], 2),
                           how="menu-exact", tid=best[2]["tid"])
            else:
                # search API fallback
                q = re.sub(r",? ?(Regular Season|Women)", "", name).strip()
                res = [d for d in self.search(sport, q) if (d.get("type") or {}).get("id") == 1]
                for d in res:
                    g = (d.get("gender") or {}).get("name", "")
                    if (g == "Women") != women:
                        continue
                    dc = (d.get("defaultCountry") or {}).get("name", "")
                    if country and dc and dc.lower() != country.lower():
                        continue
                    if _norm(d["name"]) != _norm(q):
                        continue
                    row.update(fs_name=f"{dc}: {d['name']}", how="search", tid=d.get("id"),
                               note=f"search hit {d.get('url')}; path guessed")
                    cslug = re.sub(r"[^a-z0-9]+", "-", dc.lower()).strip("-")
                    row["fs_path"] = f"/{SPORTS[sport]['fs']}/{cslug}/{d['url']}/"
                    break
                if not row["fs_path"]:
                    row["note"] = "no exact match; see candidates"
            rows.append(row)
        # verify each path resolves to a results page
        for row in rows:
            if row["fs_path"] and sport != "tennis":
                html = self.http.get(f"{SITE}{row['fs_path']}results/",
                                     cache=CACHE / sport / "check" / (_safe(row["fs_path"]) + ".html.gz"))
                row["verified"] = bool(html and "AA÷" in html)
                if not row["verified"]:
                    row["note"] = (row["note"] + "; results page empty or missing").strip("; ")
        return rows

    def _map_tennis(self, row: dict) -> dict:
        tour = row["sportybet"]
        if tour.startswith("UTR"):
            row["note"] = "UTR Pro Tennis Tour is not on Flashscore (only UTR Pro Match Series exhibitions)"
            return row
        cat = None
        if tour.startswith("Challenger"):
            cat = "challenger-men-singles"
        elif tour.startswith("WTA 125K"):
            cat = "challenger-women-singles"
        elif tour.startswith("ITF"):
            cat = "itf-women-singles" if re.search(r"ITF W\d", tour) else "itf-men-singles"
        elif tour.startswith("WTA"):
            cat = "wta-singles"
        if "Doubles" in tour:
            row["note"] = "doubles: not collected"
            return row
        row.update(fs_path=f"/tennis/{cat}/" if cat else None, how="category",
                   note="tennis is collected by whole category (every tournament in it)")
        return row

    # ---------- seasons ----------
    def seasons(self, sport: str, path: str, refresh: bool = False) -> list[tuple[str, str]]:
        """[(season label, path)] newest first, from the archive page."""
        html = self.http.get(f"{SITE}{path}archive/", cache=CACHE / sport / "archive" / (_safe(path) + ".html.gz"),
                             refresh=refresh) or ""
        html = html.replace("\\/", "/")
        base = path.rstrip("/")
        out, seen = [], set()
        for name, url in re.findall(r'\{"name":"([^"]+)","url":"([^"]+)"', html):
            if not (url == path or re.fullmatch(re.escape(base) + r"-\d{4}(?:-\d{4})?/", url)):
                continue
            if url in seen:
                continue
            seen.add(url)
            m = re.search(r"(\d{4})(?:/(\d{4}))?\s*$", name)
            label = (f"{m.group(1)}/{m.group(2)}" if m and m.group(2) else m.group(1)) if m else name
            out.append((label, url))
        if not out:
            out = [("current", path)]
        return out

    def collect_season(self, sport: str, comp: str, comp_name: str, label: str, spath: str, current: bool) -> int:
        cfg = SPORTS[sport]
        if not current:
            r = self.con.execute("SELECT done FROM seasons WHERE sport=? AND comp=? AND season=?",
                                 (sport, comp, label)).fetchone()
            if r and r[0]:
                return 0
        cdir = CACHE / sport / _safe(spath)
        html = self.http.get(f"{SITE}{spath}results/", cache=cdir / "results.html.gz", refresh=current)
        if not html:
            log(f"  {sport} {spath}: no results page")
            self._season_done(sport, comp, label, spath, 0, 0, 0)
            return 0
        recs = {kv["AA"]: (st, kv, raw) for st, kv, raw in parse_records(html)}
        sid = re.search(r"seasonId:\s*(\d+)", html)
        tid = re.search(r'"tournament_id"\s*:\s*"([A-Za-z0-9]+)"', html)
        zb = re.search(r"ZB÷(\d+)¬", html)
        allc = re.search(r"allEventsCount:\s*(\d+)", html)
        allc = int(allc.group(1)) if allc else None
        pages = 0
        if sid and tid and zb and (allc is None or len(recs) < allc):
            page, empty_run = 1, 0
            while page < 3000:
                name = f"tr_{cfg['id']}_{zb.group(1)}_{tid.group(1)}_{sid.group(1)}_{page}_1_en_1"
                txt = self.http.get(f"{FEED}/{name}", feed=True, cache=cdir / f"{name}.txt.gz", refresh=current)
                pages += 1
                got = list(parse_records(txt or ""))
                if not got:
                    break
                new = 0
                for st, kv, raw in got:
                    if kv["AA"] not in recs:
                        recs[kv["AA"]] = (st, kv, raw)
                        new += 1
                empty_run = 0 if new else empty_run + 1
                if allc and len(recs) >= allc:
                    break
                if empty_run >= 5:
                    break
                page += 1
                if page % 50 == 0:
                    log(f"    {comp} [{label}] page {page}: {len(recs)} matches")
        rows = [match_row(sport, comp, comp_name, label, st, kv, raw) for st, kv, raw in recs.values()]
        self.con.executemany(f"INSERT OR REPLACE INTO matches VALUES ({','.join('?' * 24)})", rows)
        self._season_done(sport, comp, label, spath, len(rows), allc, pages, done=0 if current else 1)
        return len(rows)

    def _season_done(self, sport, comp, label, spath, n, allc, pages, done=1):
        self.con.execute("INSERT OR REPLACE INTO seasons VALUES (?,?,?,?,?,?,?,?,?)",
                         (sport, comp, label, spath, n, allc, pages, done, dt.datetime.now().isoformat(timespec="seconds")))
        self.con.commit()

    def collect_comp(self, sport: str, path: str, name: str, from_year: int) -> None:
        try:
            seas = self.seasons(sport, path, refresh=True)
        except Exception as exc:
            log(f"WARN {sport} {path} archive: {exc}")
            return
        for i, (label, spath) in enumerate(seas):
            yrs = [int(y) for y in re.findall(r"\d{4}", label)]
            if yrs and max(yrs) < from_year:
                continue
            for attempt in range(1, 4):
                try:
                    n = self.collect_season(sport, path, name, label, spath, current=(spath == path))
                    log(f"DONE {sport} {path} [{label}]: {n} matches (requests so far {self.http.n})")
                    break
                except Exception as exc:
                    log(f"WARN {sport} {path} [{label}] attempt {attempt}/3: {exc}")
                    time.sleep(30 * attempt)

    def tennis_comps(self) -> list[tuple[str, str]]:
        cats = self.categories("tennis")
        want = set(TENNIS_CATS.values()) | set(TENNIS_ITF)
        out = []
        for c in cats:
            slug = c["url"].strip("/").split("/")[-1]
            if slug in want:
                for t in self.templates("tennis", c["id"]):
                    out.append((t["path"], f"{c['name']}: {t['name']}"))
        return out

    # ---------- stats ----------
    def fetch_stats(self, sport: str, eid: str) -> dict | None:
        path = CACHE / sport / "stats" / f"dts7_{eid}.json.gz"
        txt = self.http.get(GQL, params={"_hash": "dts", "eventId": eid, "providerId": "7"})
        if not txt:
            return None
        payload = json.loads(txt)
        entries = (((payload.get("data") or {}).get("findEventById") or {}).get("teamStats") or {}).get("entries") or []
        if entries:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(gzip.compress(txt.encode("utf-8")))
        return payload


# ------------------------------------------------------------------ commands
def load_map() -> list[dict]:
    return json.loads(MAP.read_text(encoding="utf-8")) if MAP.exists() else []


def cmd_map(a) -> None:
    c = Collector()
    comps = sportybet_comps()
    allrows = [r for r in load_map() if a.sport and r["sport"] != a.sport]
    for sport in ORDER:
        if a.sport and sport != a.sport:
            continue
        rows = c.map_sport(sport, comps.get(sport, {}))
        ok = sum(1 for r in rows if r["fs_path"] and r.get("verified", True))
        log(f"MAP {sport}: {ok}/{len(rows)} SportyBet competitions mapped")
        for r in rows:
            if not r["fs_path"] or not r.get("verified", True):
                log(f"   UNMAPPED {sport} | {r['sportybet']} | {r['note']}")
        allrows += rows
    MAP.write_text(json.dumps(allrows, indent=1, ensure_ascii=False), encoding="utf-8")
    log(f"saved {MAP}")


def comp_list(sport: str, c: Collector) -> list[tuple[str, str]]:
    if sport == "tennis":
        return c.tennis_comps()
    seen, out = set(), []
    if sport == "snooker":  # few events a year each: take every Flashscore snooker tournament
        for cat in c.categories("snooker"):
            for t in c.templates("snooker", cat["id"]):
                if t["path"] not in seen:
                    seen.add(t["path"])
                    out.append((t["path"], f"{cat['name']}: {t['name']}"))
        return out
    for r in load_map():
        if r["sport"] == sport and r["fs_path"] and r.get("verified", True) and r["fs_path"] not in seen:
            seen.add(r["fs_path"])
            out.append((r["fs_path"], r.get("fs_name") or r["sportybet"]))
    for p in EXTRA.get(sport, []):
        if p not in seen:
            out.append((p, p))
    return out


def cmd_collect(a, sports: list[str]) -> None:
    c = Collector(a.interval)
    for sport in sports:
        comps = comp_list(sport, c)
        if a.comp:
            comps = [x for x in comps if a.comp in x[0]]
        fy = a.from_year or SPORTS[sport]["from_year"]
        log(f"=== {sport}: {len(comps)} Flashscore competitions, seasons ending {fy}+")
        for i, (path, name) in enumerate(comps, 1):
            log(f"--- {sport} {i}/{len(comps)} {path} ({name})")
            c.collect_comp(sport, path, name, fy)
        log(f"=== {sport} finished")
    log("ALL DONE")


def cmd_stats(a) -> None:
    c = Collector(a.interval)
    since = int(dt.datetime(a.from_year or 2024, 1, 1).timestamp())
    q = ("SELECT event_id, home_id, away_id, home_pid, away_pid FROM matches m WHERE sport=? AND ab='3' AND ts>=? "
         "AND NOT EXISTS (SELECT 1 FROM stats_done d WHERE d.event_id=m.event_id)")
    args = [a.sport, since]
    if a.comp:
        q += " AND comp LIKE ?"
        args.append(f"%{a.comp}%")
    q += " ORDER BY ts DESC"
    todo = c.con.execute(q, args).fetchall()
    if a.limit:
        todo = todo[:a.limit]
    log(f"=== stats {a.sport}: {len(todo)} matches to fetch")
    for i, (eid, hid, aid, hp, ap) in enumerate(todo, 1):
        try:
            p = c.fetch_stats(a.sport, eid) or {}
        except Exception as exc:
            log(f"  WARN stats {eid}: {exc}")
            continue
        entries = (((p.get("data") or {}).get("findEventById") or {}).get("teamStats") or {}).get("entries") or []
        side_of = {hid: "home", aid: "away", hp: "home", ap: "away"}
        rows = []
        for e in entries:
            side = side_of.get(e.get("teamId"))
            if side:
                rows.append((eid, int(e.get("eventStageId") or 0), side, e.get("typeId"), e.get("value"),
                             e.get("rawValue")))
        c.con.executemany("INSERT OR REPLACE INTO stats VALUES (?,?,?,?,?,?)", rows)
        c.con.execute("INSERT OR REPLACE INTO stats_done VALUES (?,?,?,?)",
                      (eid, len(rows), "dts7", dt.datetime.now().isoformat(timespec="seconds")))
        if i % 50 == 0:
            c.con.commit()
        if i % 500 == 0:
            log(f"  stats {a.sport}: {i}/{len(todo)}")
    c.con.commit()
    log(f"=== stats {a.sport} finished")


def cmd_status(a) -> None:
    con = _db()
    print("finished = AB 3 (incl. walkover/awarded/retired); scheduled fixtures on current-season pages are kept too")
    for sport, n, nc, ns, mn, mx in con.execute(
            "SELECT sport, COUNT(*), COUNT(DISTINCT comp), COUNT(DISTINCT comp||season), MIN(ts), MAX(ts) FROM matches "
            "WHERE ab='3' GROUP BY sport ORDER BY 2 DESC"):
        st = con.execute("SELECT COUNT(*) FROM stats_done d JOIN matches m USING(event_id) WHERE m.sport=? AND d.n>0",
                         (sport,)).fetchone()[0]
        print(f"{sport:13s} {n:8d} finished  {nc:4d} comps  {ns:5d} comp-seasons  "
              f"{dt.datetime.utcfromtimestamp(mn):%Y-%m-%d} -> {dt.datetime.utcfromtimestamp(mx):%Y-%m-%d}  "
              f"with stats {st}")
    if a.detail:
        for r in con.execute("SELECT sport, comp, season, COUNT(*) FROM matches WHERE ab='3' AND sport LIKE ? "
                             "GROUP BY 1,2,3 ORDER BY 1,2,3", (a.detail if a.detail != "all" else "%",)):
            print(*r, sep=" | ")


def cmd_verify(a) -> None:
    con = _db()
    kind = SPORTS[a.sport]["kind"]
    rows = con.execute("SELECT event_id, comp, season, home, away, home_score, away_score, home_reg, away_reg, "
                       "periods, ac, status, raw FROM matches WHERE sport=? AND ab='3'", (a.sport,)).fetchall()
    dup = con.execute("SELECT COUNT(*) - COUNT(DISTINCT event_id) FROM matches").fetchone()[0]
    bad = 0
    codes: dict[str, int] = {}
    for r in rows:
        codes[r[11]] = codes.get(r[11], 0) + 1
    for r in rows:
        if not _consistent(kind, r):
            bad += 1
    print(f"{a.sport}: {len(rows)} finished matches, duplicates {dup}, status codes {codes}")
    print(f"  period scores inconsistent with final: {bad} ({bad / max(1, len(rows)):.2%})")
    random.seed(a.seed)
    for r in random.sample(rows, min(a.n, len(rows))):
        ok = _consistent(kind, r)
        print(f"  {r[0]} {r[1]} [{r[2]}] {r[3]} v {r[4]}: {r[5]}-{r[6]} (reg {r[7]}-{r[8]}) periods {r[9]} "
              f"status {r[11]} -> {'OK' if ok else 'MISMATCH'}")
        if a.raw:
            print("     RAW:", re.sub(r"¬(?!(AA|AD|AB|AC|AE|AF|AG|AH|AT|AU|B[A-V]|D[A-J])÷)[^¬]*", "", r[12])[:400])
    if a.show_bad:
        for r in [r for r in rows if not _consistent(kind, r)][:a.show_bad]:
            print("  BAD", r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8], r[9], r[11])


def _consistent(kind: str, r) -> bool:
    hs, as_, hr, ar, periods, status = r[5], r[6], r[7], r[8], json.loads(r[9] or "[]"), r[11]
    if status in ("retired", "walkover", "awarded", "abandoned", "interrupted", "cancelled", "postponed"):
        return True
    if hs is None or as_ is None:
        return False
    if kind == "sum":
        try:
            sh = sum(p[0] for p in periods if isinstance(p[0], int))
            sa = sum(p[1] for p in periods if isinstance(p[1], int))
        except TypeError:
            return False
        # basketball/handball: periods incl. overtime add up to the final (AT/AU = score after regulation);
        # hockey/football-style: periods incl. OT add up to AT/AU, the shoot-out goal is only in AG/AH
        return bool(periods) and ((sh, sa) == (hs, as_) or (sh, sa) == (hr, ar))
    if kind == "sets":
        wh = sum(1 for p in periods if isinstance(p[0], int) and isinstance(p[1], int) and p[0] > p[1])
        wa = sum(1 for p in periods if isinstance(p[0], int) and isinstance(p[1], int) and p[1] > p[0])
        return wh == hs and wa == as_
    return True  # frames: no per-frame check


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("map")
    p.add_argument("--sport", choices=list(SPORTS))
    for name in ("collect", "collect-all", "stats"):
        p = sub.add_parser(name)
        if name != "collect-all":
            p.add_argument("--sport", choices=list(SPORTS), required=True)
        else:
            p.add_argument("--skip", nargs="*", default=[])
        p.add_argument("--comp", default=None)
        p.add_argument("--from", dest="from_year", type=int, default=None)
        p.add_argument("--limit", type=int, default=None)
        p.add_argument("--interval", type=float, default=1.0, help="seconds between requests")
    p = sub.add_parser("status")
    p.add_argument("--detail", default=None, help="sport name or 'all': counts per comp and season")
    p = sub.add_parser("verify")
    p.add_argument("--sport", choices=list(SPORTS), required=True)
    p.add_argument("--n", type=int, default=10)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--raw", action="store_true")
    p.add_argument("--show-bad", type=int, default=0)
    a = ap.parse_args()
    if a.cmd == "map":
        cmd_map(a)
    elif a.cmd == "collect":
        cmd_collect(a, [a.sport])
    elif a.cmd == "collect-all":
        cmd_collect(a, [s for s in ORDER if s not in a.skip])
    elif a.cmd == "stats":
        cmd_stats(a)
    elif a.cmd == "status":
        cmd_status(a)
    elif a.cmd == "verify":
        cmd_verify(a)


if __name__ == "__main__":
    sys.exit(main())
