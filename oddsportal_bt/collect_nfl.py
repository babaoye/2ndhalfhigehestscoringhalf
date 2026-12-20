"""B7 American Football collector (nflverse GitHub Releases -> tracking/nfl/).

Unlocks DATA_GAPS.md B7 markets:
  player passing, rushing and receiving yards, receptions, team totals, quarter totals.

Downloads official free nflverse CSVs:
  - games.csv (schedules + scores since 1999)
  - player_stats_{season}.csv (weekly player stats, 2019..2025)

Usage:
  python oddsportal_bt/collect_nfl.py
"""
from __future__ import annotations

from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "tracking" / "nfl"

GAMES_URL = "https://github.com/nflverse/nfldata/raw/master/data/games.csv"
PLAYER_STATS_URL = "https://github.com/nflverse/nflverse-data/releases/download/player_stats/player_stats_{season}.csv"
SEASONS = [2019, 2020, 2021, 2022, 2023, 2024, 2025]


def download(sess: requests.Session, url: str, dest: Path) -> bool:
    if dest.exists() and dest.stat().st_size > 1000:
        print(f"  cached: {dest.name} ({dest.stat().st_size:,} bytes)", flush=True)
        return True
    r = sess.get(url, timeout=60, allow_redirects=True)
    if r.status_code != 200:
        print(f"  WARN {dest.name}: HTTP {r.status_code}", flush=True)
        return False
    dest.write_bytes(r.content)
    print(f"  saved:  {dest.name} ({len(r.content):,} bytes)", flush=True)
    return True


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    sess = requests.Session()
    sess.headers.update({"User-Agent": "Mozilla/5.0"})
    download(sess, GAMES_URL, OUT_DIR / "games.csv")
    for s in SEASONS:
        download(sess, PLAYER_STATS_URL.format(season=s), OUT_DIR / f"player_stats_{s}.csv")
    print(f"DONE NFL -> {OUT_DIR}", flush=True)


if __name__ == "__main__":
    main()
