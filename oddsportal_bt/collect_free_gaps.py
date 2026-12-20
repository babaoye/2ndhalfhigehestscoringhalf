"""Download the remaining free DATA_GAPS files (tracking/DATA_GAPS.md, section B). No login, no keys.

  B5   MoneyPuck NHL shot CSVs (every shot with xG), seasons 2015-16 -> now  -> tracking/moneypuck/shots_{YYYY}.zip
       + team season summaries                                               -> tracking/moneypuck/teams_{YYYY}.csv
  B12  TennisMyLife ATP main-tour matches with serve stats (aces, double faults,
       break points), 2018 -> now (Challenger files are already on disk)    -> tracking/tdata/tml/{YYYY}.csv
  B12  TennisMyLife WTA matches with the same serve stats, 2018 -> now        -> tracking/tdata/tml/{YYYY}_wta.csv
       (Jeff Sackmann's tennis_wta GitHub repo no longer exists, checked 2026-12-20)
  B7   nflverse weekly player stats 2025 (new release name stats_player)    -> tracking/nfl/stats_player_week_2025.csv
  B3   Understat: site was down on 2026-12-20 ("We will come back soon"); `understat` only checks if it is back.

Files are saved exactly as downloaded. Finished past seasons are skipped if already on disk; the current
season's files are always re-downloaded. Usage (from oddsportal_bt/):
  python collect_free_gaps.py [moneypuck] [tml] [wta] [nfl] [understat]     (no argument = all)
"""
from __future__ import annotations

import sys
import time
from datetime import date
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
TRACK = ROOT / "tracking"
UA = {"User-Agent": "Mozilla/5.0 (free-data research collector)"}
TODAY = date.today()
NHL_CUR = TODAY.year if TODAY.month >= 9 else TODAY.year - 1   # MoneyPuck names a season by its start year


def fetch(url: str, dest: Path, *, refresh: bool = False) -> str:
    if dest.exists() and dest.stat().st_size > 0 and not refresh:
        return f"skip  {dest.name} (on disk)"
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    try:
        with requests.get(url, headers=UA, stream=True, timeout=120) as r:
            if r.status_code != 200:
                return f"MISS  {dest.name}: HTTP {r.status_code} {url}"
            with open(tmp, "wb") as f:
                for chunk in r.iter_content(1 << 20):
                    f.write(chunk)
        tmp.replace(dest)
        time.sleep(1.0)
        return f"saved {dest.name} ({dest.stat().st_size / 1e6:.1f} MB)"
    except Exception as exc:
        tmp.unlink(missing_ok=True)
        return f"FAIL  {dest.name}: {exc}"


def moneypuck() -> None:
    out = TRACK / "moneypuck"
    for y in range(2015, NHL_CUR + 1):
        cur = y == NHL_CUR
        print(fetch(f"https://peter-tanner.com/moneypuck/downloads/shots_{y}.zip", out / f"shots_{y}.zip", refresh=cur), flush=True)
        print(fetch(f"https://moneypuck.com/moneypuck/playerData/seasonSummary/{y}/regular/teams.csv",
                    out / f"teams_{y}.csv", refresh=cur), flush=True)


def tml() -> None:
    out = TRACK / "tdata" / "tml"
    for y in range(2018, TODAY.year + 1):
        print(fetch(f"https://stats.tennismylife.org/data/{y}.csv", out / f"{y}.csv", refresh=y >= TODAY.year - 1), flush=True)


def wta() -> None:
    out = TRACK / "tdata" / "tml"
    for y in range(2018, TODAY.year + 1):
        print(fetch(f"https://stats.tennismylife.org/data/{y}_wta.csv", out / f"{y}_wta.csv", refresh=y >= TODAY.year - 1), flush=True)


def nfl() -> None:
    out = TRACK / "nfl"
    print(fetch("https://github.com/nflverse/nflverse-data/releases/download/stats_player/stats_player_week_2025.csv",
                out / "stats_player_week_2025.csv", refresh=True), flush=True)


def understat() -> None:
    r = requests.get("https://understat.com/league/EPL", headers=UA, timeout=60)
    down = "come back soon" in r.text or "errors.css" in r.text
    print("Understat:", "still down (holding page)" if down else "BACK UP: a collector can be written now", flush=True)


if __name__ == "__main__":
    jobs = {"moneypuck": moneypuck, "tml": tml, "wta": wta, "nfl": nfl, "understat": understat}
    for name in (sys.argv[1:] or list(jobs)):
        print(f"== {name}", flush=True)
        jobs[name]()
