"""NCAA college football (FBS/FCS) history collector. Free, no login, no API key.

Sources (all public GitHub files of the sportsdataverse project, mirrored from ESPN / CollegeFootballData):
  1. github.com/sportsdataverse/sportsdataverse-data releases (one release tag = one dataset, one file per season)
       espn_cfb_schedules    cfb_schedule_{yr}   every game ESPN lists (FBS, FCS, D2, D3), scores, status, notes
       espn_cfb_linescores   linescores_{yr}     quarter-by-quarter points per team (+ OT periods)
       espn_cfb_team_box     team_box_{yr}       team box score (yards, first downs, turnovers ...)
       espn_cfb_player_box   player_box_{yr}     player box (passing/rushing/receiving yards, receptions, TDs ...)
       espn_cfb_betting      betting_{yr}        ESPN pickcenter: closing spread / total / moneyline
       cfb_matchup_line      cfb_matchup_line_{yr}  CFBD betting lines per game (several books, open + close)
       espn_cfb_event_odds   event_odds_2026     ESPN odds snapshot of the current season (parquet only)
       cfb_schedules         cfb_schedules_{yr}  CFBD schedule (FBS + FCS + D2/D3, Elo, notes)
       cfbfastR_cfb_pbp      play_by_play_{yr}.parquet   CFBD play-by-play with EPA/WP (~120 MB a season)
  2. github.com/sportsdataverse/cfbfastR-data (raw files in the repo)
       betting/csv/cfb_line_odds.csv.gz          2006-2025 moneyline/spread/total odds from many books
       schedules/csv/cfb_schedules_{yr}.csv      CFBD schedule (FBS only in 2026)
       teams/teams_colors_logos.csv              team ids / names / conferences

Where things go (original file names, never edited):
  tracking/ncaaf/{release_tag}/{file}      e.g. tracking/ncaaf/espn_cfb_linescores/linescores_2024.csv.gz
  tracking/ncaaf/cfbfastR-data/{path}      e.g. tracking/ncaaf/cfbfastR-data/betting/csv/cfb_line_odds.csv.gz
Format choice per season: .csv.gz if the release has it, else .csv, else .parquet (play-by-play: parquet,
4x smaller than its csv; reading parquet needs `pip install pyarrow`).

Usage (run from oddsportal_bt/):
  python collect_ncaaf.py list                    # what would be downloaded (no downloads)
  python collect_ncaaf.py collect [--from 2014] [--to 2026] [--no-pbp] [--only TAG[,TAG]]
  python collect_ncaaf.py refresh                 # re-download the current season's files (they grow weekly)
  python collect_ncaaf.py status                  # files and sizes on disk
Resumable: a file whose size on disk equals the server's size is skipped. Downloads go to *.part, then rename.
Log: oddsportal_bt/ncaaf_log.txt
"""
from __future__ import annotations

import argparse
import re
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "tracking" / "ncaaf"
LOG = Path(__file__).resolve().parent / "ncaaf_log.txt"
UA = {"User-Agent": "Mozilla/5.0 (research data collector)"}
REL = "https://github.com/sportsdataverse/sportsdataverse-data"
RAW = "https://raw.githubusercontent.com/sportsdataverse/cfbfastR-data/main"
CURRENT = 2026

# release tag -> file stem (season number follows the stem)
TAGS = {
    "espn_cfb_schedules": "cfb_schedule_",
    "espn_cfb_linescores": "linescores_",
    "espn_cfb_team_box": "team_box_",
    "espn_cfb_player_box": "player_box_",
    "espn_cfb_betting": "betting_",
    "cfb_matchup_line": "cfb_matchup_line_",
    "espn_cfb_event_odds": "event_odds_",
    "cfb_schedules": "cfb_schedules_",
    "cfbfastR_cfb_pbp": "play_by_play_",
}
PBP = "cfbfastR_cfb_pbp"
RAW_FILES = ["betting/csv/cfb_line_odds.csv.gz", "teams/teams_colors_logos.csv"]
RAW_SEASONAL = "schedules/csv/cfb_schedules_{yr}.csv"


def log(msg: str) -> None:
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def get(url: str, tries: int = 4) -> bytes:
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            if i == tries - 1:
                raise
            log(f"  retry {i + 1} {url}: {e}")
            time.sleep(3 + 5 * i)
    return b""


def remote_size(url: str) -> int | None:
    try:
        req = urllib.request.Request(url, headers=UA, method="HEAD")
        with urllib.request.urlopen(req, timeout=60) as r:
            n = r.headers.get("Content-Length")
            return int(n) if n else None
    except Exception:  # noqa: BLE001
        return None


def release_assets(tag: str) -> list[str]:
    html = get(f"{REL}/releases/expanded_assets/{tag}").decode("utf-8", "replace")
    return sorted(set(re.findall(rf"/releases/download/{re.escape(tag)}/([^\"?#]+)", html)))


def pick(tag: str, assets: list[str], y0: int, y1: int) -> list[str]:
    stem = TAGS[tag]
    by_year: dict[int, list[str]] = {}
    for a in assets:
        m = re.fullmatch(re.escape(stem) + r"(\d{4})\.(csv\.gz|csv|parquet)", a)
        if m and y0 <= int(m.group(1)) <= y1:
            by_year.setdefault(int(m.group(1)), []).append(a)
    pref = ["parquet"] if tag == PBP else ["csv.gz", "csv", "parquet"]
    out = []
    for yr in sorted(by_year):
        for ext in pref:
            f = f"{stem}{yr}.{ext}"
            if f in by_year[yr]:
                out.append(f)
                break
    return out


def download(url: str, dest: Path, force: bool = False) -> str:
    size = remote_size(url)
    if dest.exists() and not force and (size is None or dest.stat().st_size == size):
        return "skip"
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    for i in range(4):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=120) as r, part.open("wb") as f:
                while True:
                    chunk = r.read(1 << 20)
                    if not chunk:
                        break
                    f.write(chunk)
            if size is not None and part.stat().st_size != size:
                raise IOError(f"size {part.stat().st_size} != {size}")
            part.replace(dest)
            return f"ok {dest.stat().st_size / 1e6:.1f} MB"
        except Exception as e:  # noqa: BLE001
            log(f"  retry {i + 1} {url}: {e}")
            time.sleep(5 + 10 * i)
    return "FAILED"


def plan(y0: int, y1: int, pbp: bool, only: set[str] | None) -> list[tuple[str, Path]]:
    jobs: list[tuple[str, Path]] = []
    for tag in TAGS:
        if (tag == PBP and not pbp) or (only and tag not in only):
            continue
        assets = release_assets(tag)
        files = pick(tag, assets, y0, y1)
        for extra in ("timestamp.txt",):
            if extra in assets:
                files.append(extra)
        for f in files:
            jobs.append((f"{REL}/releases/download/{tag}/{f}", DATA / tag / f))
        time.sleep(1)
    if not only or "cfbfastR-data" in only:
        rels = list(RAW_FILES) + [RAW_SEASONAL.format(yr=y) for y in range(y0, y1 + 1)]
        for p in rels:
            jobs.append((f"{RAW}/{p}", DATA / "cfbfastR-data" / p))
    return jobs


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["list", "collect", "refresh", "status"])
    ap.add_argument("--from", dest="y0", type=int, default=2014)
    ap.add_argument("--to", dest="y1", type=int, default=CURRENT)
    ap.add_argument("--no-pbp", action="store_true")
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    only = set(a.only.split(",")) if a.only else None

    if a.cmd == "status":
        tot = 0
        for d in sorted(p for p in DATA.rglob("*") if p.is_dir()):
            fs = [f for f in d.iterdir() if f.is_file()]
            if fs:
                s = sum(f.stat().st_size for f in fs)
                tot += s
                print(f"{d.relative_to(DATA)}: {len(fs)} files, {s / 1e6:.1f} MB")
        print(f"total {tot / 1e9:.2f} GB")
        return

    if a.cmd == "refresh":
        a.y0 = a.y1 = CURRENT
    jobs = plan(a.y0, a.y1, not a.no_pbp, only)
    if a.cmd == "list":
        for url, dest in jobs:
            print(dest.relative_to(DATA), "<-", url)
        print(len(jobs), "files")
        return
    log(f"collect {a.y0}-{a.y1} pbp={not a.no_pbp} only={a.only or 'all'}: {len(jobs)} files")
    bad = 0
    for url, dest in jobs:
        force = a.cmd == "refresh" or dest.name == "timestamp.txt"
        r = download(url, dest, force=force)
        if r != "skip":
            log(f"  {dest.relative_to(DATA)}: {r}")
        bad += r == "FAILED"
        time.sleep(0.5)
    log(f"done, {bad} failed")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
