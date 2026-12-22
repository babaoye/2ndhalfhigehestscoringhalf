"""Collect Flashscore FT/1H/2H match stats for football leagues OUTSIDE the 22 validated ones (FS_LG in longshot.py).

Why: any football league outside the 22 is capped at Tier 2 because no backtest covers it. This script only
downloads the data (into the same flashscore.db / fs_matches table, same format as flashscore_client.py) so
those leagues can be backtested later. It does NOT change FS_LG, models or tiers.

It uses flashscore_client.py unchanged (imported, never edited). The only difference from `flashscore_client.py
collect`: season URLs are read from each league's Flashscore /archive/ page, so sponsor renames
(e.g. "serie-a-betano") and calendar-year seasons (Brazil, MLS, Scandinavia, Japan...) resolve correctly, and
`current` is only used for the season with no year in its URL (as in the existing 22 leagues).
Rows are stored with league = the slug below and season = "2022-2023"... / "2022"... / "current".

Polite: 1 request/second, every response cached in cache_fs/, resumable (games with stats are skipped).

Usage (from oddsportal_bt/):
  python collect_fs_more_leagues.py probe                # check each slug: seasons found + does a 2025 game have stats
  python collect_fs_more_leagues.py collect              # collect every league in LEAGUES (log: fs_more_leagues_log.txt)
  python collect_fs_more_leagues.py collect --only usa/mls brazil/serie-a
  python collect_fs_more_leagues.py verify               # per league/season: listed vs stored vs % with stats
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
import time
from datetime import datetime
from pathlib import Path

from flashscore_client import FLASHSCORE_SITE, FlashscoreClient

HERE = Path(__file__).resolve().parent
LOG = HERE / "fs_more_leagues_log.txt"
STATE = HERE / "reports" / "fs_more_leagues_seasons.json"   # league -> {season label: url, listed: n}
FIRST_YEAR = 2022

# SportyBet tour name -> Flashscore country/slug. Order = priority (SportyBet listing frequency, then size).
LEAGUES = {
    "Spain - Primera Federacion": ["spain/primera-rfef-group-1", "spain/primera-rfef-group-2"],
    "Italy - Serie C": ["italy/serie-c-group-a", "italy/serie-c-group-b", "italy/serie-c-group-c"],
    "Saudi Arabia - Saudi Pro League": ["saudi-arabia/saudi-professional-league"],
    "Russia - Premier League": ["russia/premier-league"],
    "Australia - A-League": ["australia/a-league"],
    "Portugal - Liga Portugal 2": ["portugal/liga-portugal-2"],
    "Indonesia - Super League": ["indonesia/super-league"],
    "Austria - Bundesliga": ["austria/bundesliga"],
    "USA - MLS": ["usa/mls"],
    "Greece - Super League 2": ["greece/super-league-2"],
    "Turkiye - 1. Lig": ["turkey/1-lig"],
    "Cyprus - 1st Division": ["cyprus/cyprus-league"],
    "India - Indian Super League": ["india/isl"],
    "Egypt - Premier League": ["egypt/premier-league"],
    "Germany - 3. Liga": ["germany/3-liga"],
    "England - National League": ["england/national-league"],
    "Hungary - NB I": ["hungary/nb-i"],
    "South Africa - Premiership": ["south-africa/premiership"],
    "Thailand - Thai League 1": ["thailand/thai-league-1"],
    "Morocco - Botola Pro D1": ["morocco/botola-pro"],
    "Tunisia - Ligue 1": ["tunisia/ligue-professionnelle-1"],
    "Argentina - Primera LPF": ["argentina/liga-profesional"],
    "Sweden - Allsvenskan": ["sweden/allsvenskan"],
    "Mexico - Liga MX": ["mexico/liga-mx"],
    "Belgium - Challenger Pro League": ["belgium/challenger-pro-league"],
    "Norway - 1st Division": ["norway/obos-ligaen"],
    "England - League One": ["england/league-one"],
    "England - League Two": ["england/league-two"],
    "France - Ligue 2": ["france/ligue-2"],
    "Brazil - Serie A": ["brazil/serie-a"],
    "Brazil - Serie B": ["brazil/serie-b"],
    "Netherlands - Eerste Divisie": ["netherlands/eerste-divisie"],
    "Scotland - Championship": ["scotland/championship"],
    "Croatia - HNL": ["croatia/hnl"],
    "Serbia - Superliga": ["serbia/mozzart-bet-super-liga"],
    "Ukraine - Premier League": ["ukraine/premier-league"],
    "Israel - Premier League": ["israel/ligat-ha-al"],
    "Bulgaria - Parva Liga": ["bulgaria/parva-liga"],
    "Slovakia - Superliga": ["slovakia/nike-liga"],
    "Slovenia - PrvaLiga": ["slovenia/prva-liga"],
    "Republic of Korea - K League 1": ["south-korea/k-league-1"],
    "China - Super League": ["china/super-league"],
    "Japan - J.League 2": ["japan/j2-league"],
    "Finland - Veikkausliiga": ["finland/veikkausliiga"],
    "Austria - 2. Liga": ["austria/2-liga"],
    "Switzerland - Challenge League": ["switzerland/challenge-league"],
    "Sweden - Superettan": ["sweden/superettan"],
    "Denmark - 1st Division": ["denmark/1st-division"],
    "Chile - Primera Division": ["chile/liga-de-primera"],
    "Colombia - Primera A": ["colombia/primera-a"],
    "Qatar - Stars League": ["qatar/qsl"],
    "United Arab Emirates - Pro League": ["united-arab-emirates/uae-league"],
    "Algeria - Ligue 1": ["algeria/ligue-1"],
    "Vietnam - V-League 1": ["vietnam/v-league-1"],
    "Ghana - Premier League": ["ghana/premier-league"],
    "Nigeria - Premier League": ["nigeria/npfl"],
    # multi-group lower leagues: probed, collected only if Flashscore has stats for them
    "Spain - Segunda Federacion": ["spain/segunda-rfef-group-1"],
    "Portugal - Campeonato de Portugal": ["portugal/campeonato-de-portugal-group-a"],
    "Greece - Gamma Ethniki": ["greece/gamma-ethniki-group-1"],
    "Italy - Serie D": ["italy/serie-d-group-a"],
    # "Spain - U19 Division de Honor Juvenil": not on Flashscore's Spain page (youth) -> unmapped
    "Portugal - Liga Portugal 3": ["portugal/liga-3"],
    "Thailand - Thai League 2": ["thailand/thai-league-2"],
}


def log(msg: str) -> None:
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def season_urls(client: FlashscoreClient, slug: str) -> dict:
    """{label: results_url} for seasons starting FIRST_YEAR or later, read from the /archive/ page."""
    html = client._get(f"{FLASHSCORE_SITE}/football/{slug}/archive/").text
    m = re.search(r"archive_data\s*=\s*(\{.*?\});", html, re.S)
    if not m:
        raise RuntimeError("no archive_data on archive page")
    seasons = json.loads(m.group(1))["seasons"]
    out = {}
    for s in seasons:
        url = s["url"].rstrip("/")
        ym = re.search(r"-(\d{4})(?:-(\d{4}))?$", url)
        if not ym:
            out["current"] = f"{FLASHSCORE_SITE}{url}/results/"
            continue
        if int(ym.group(1)) < FIRST_YEAR:
            continue
        label = ym.group(1) + (f"-{ym.group(2)}" if ym.group(2) else "")
        out[label] = f"{FLASHSCORE_SITE}{url}/results/"
    return out


def collect_one(client: FlashscoreClient, slug: str, label: str, url: str) -> tuple:
    matches = client.get_season_matches(url, league=slug, season=label)
    with sqlite3.connect(client.db_path, timeout=60) as con:
        done = {r[0] for r in con.execute(
            "SELECT event_id FROM fs_matches WHERE league=? AND stats_source NOT IN ('', 'none')", (slug,))}
    todo = [m for m in matches if m.event_id not in done]
    use_gql = label == "current" or label.startswith(("2025-", "2026"))
    saved = with_stats = 0
    for m in todo:
        try:
            stats, src = client.fetch_match_stats(m.event_id, home_id=m.home_id, away_id=m.away_id, use_gql=use_gql)
        except Exception as exc:  # network hiccup: leave it for the next run
            log(f"  WARN {slug} {label} {m.event_id}: {exc}")
            time.sleep(10)
            continue
        m.stats_source = src
        if stats:
            m.home_ft, m.away_ft = stats.get("home_ft"), stats.get("away_ft")
            m.home_1h, m.away_1h = stats.get("home_1h"), stats.get("away_1h")
            m.home_2h_stats, m.away_2h_stats = stats.get("home_2h"), stats.get("away_2h")
            with_stats += 1
        for _ in range(5):
            try:
                client.save_match(m)
                break
            except sqlite3.OperationalError:
                time.sleep(5)
        saved += 1
        if saved % 100 == 0:
            log(f"  [{slug} {label}] {saved}/{len(todo)} (with stats {with_stats})")
    return len(matches), len(todo), with_stats


def cmd_probe(client, only):
    res = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    for tour, slugs in LEAGUES.items():
        for slug in slugs:
            if only and slug not in only:
                continue
            try:
                su = season_urls(client, slug)
            except Exception as exc:
                log(f"PROBE FAIL {slug} ({tour}): {exc}")
                res[slug] = {"tour": tour, "error": str(exc)}
                continue
            # a game from the last finished season (2nd newest label) -> are there stats?
            labels = sorted(k for k in su if k != "current")
            test = labels[-1] if labels else "current"
            ms = client.get_season_matches(su[test], league=slug, season=test)
            ok = 0
            for m in ms[-3:]:
                st, src = client.fetch_match_stats(m.event_id, home_id=m.home_id, away_id=m.away_id, use_gql=True)
                if st.get("home_ft", {}).get("corners") is not None:
                    ok += 1
            if ok == 0 and len(labels) > 1:  # last season may be odd (e.g. ISL 2025-26): try the one before
                for m in client.get_season_matches(su[labels[-2]], league=slug, season=labels[-2])[100:103]:
                    st, src = client.fetch_match_stats(m.event_id, home_id=m.home_id, away_id=m.away_id, use_gql=True)
                    ok += st.get("home_ft", {}).get("corners") is not None
            res[slug] = {"tour": tour, "seasons": sorted(su), "test_season": test, "listed": len(ms), "stats_3": ok}
            log(f"PROBE {slug:45s} seasons={','.join(sorted(su))} test={test} listed={len(ms)} corners_in_last3={ok}")
    STATE.write_text(json.dumps(res, indent=1), encoding="utf-8")


def cmd_collect(client, only):
    probe = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    for tour, slugs in LEAGUES.items():
        for slug in slugs:
            if only and slug not in only:
                continue
            p = probe.get(slug, {})
            if not only and (p.get("error") or p.get("stats_3", 0) == 0):
                log(f"SKIP {slug}: probe found no stats / no archive")
                continue
            su = retry(lambda: season_urls(client, slug), f"archive {slug}")
            if su is None:
                log(f"FAIL {slug}: archive page not readable")
                continue
            for label in sorted(su, key=lambda k: (k == "current", k)):
                r = retry(lambda: collect_one(client, slug, label, su[label]), f"{slug} [{label}]")
                if r:
                    log(f"DONE {slug} [{label}] listed={r[0]} fetched_now={r[1]} with_stats_now={r[2]}")
    log("ALL MORE-LEAGUES COMPLETE")


def retry(fn, what, tries=4):
    """A read timeout on one page must not skip a whole season: try again with a growing pause."""
    for i in range(tries):
        try:
            return fn()
        except Exception as exc:
            log(f"WARN {what} (try {i + 1}/{tries}): {exc}")
            time.sleep(30 * (i + 1))
    return None


def cmd_verify(client, only):
    slugs = [s for v in LEAGUES.values() for s in v if not only or s in only]
    with sqlite3.connect(client.db_path, timeout=60) as con:
        for slug in slugs:
            rows = con.execute(
                "SELECT season, COUNT(*), SUM(stats_source NOT IN ('','none')), "
                "SUM(home_ft_json LIKE '%\"corners\"%'), SUM(home_score IS NULL) FROM fs_matches "
                "WHERE league=? GROUP BY season ORDER BY season", (slug,)).fetchall()
            for s, n, ws, wc, ns in rows:
                print(f"{slug:45s} {s:10s} stored={n:4d} stats={ws or 0:4d} ({100*(ws or 0)/n:5.1f}%) "
                      f"corners={wc or 0:4d} no_score={ns or 0}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["probe", "collect", "verify"])
    ap.add_argument("--only", nargs="*", default=None)
    ap.add_argument("--passes", type=int, default=2, help="collect: passes over the list (2nd pass fills anything skipped)")
    a = ap.parse_args()
    client = FlashscoreClient(min_interval_sec=1.0, timeout=30)
    if a.cmd == "collect":
        for i in range(a.passes):
            log(f"=== collect pass {i + 1}/{a.passes} ===")
            cmd_collect(client, set(a.only or []))
        return
    {"probe": cmd_probe, "verify": cmd_verify}[a.cmd](client, set(a.only or []))


if __name__ == "__main__":
    sys.exit(main())
