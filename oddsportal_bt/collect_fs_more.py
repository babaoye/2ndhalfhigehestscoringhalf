"""Flashscore stats for football leagues OUTSIDE the 22 backtested ones (rule 3 caps those at Tier 2 until backtested).

Leagues: professional leagues SportyBet lists (price archive, Dec 2026) or lists in season, checked on 2026-12-20 to have
Flashscore match stats (>= 9 stat fields). Same collector as flashscore_client.py (same raw cache cache_fs/), but a
SEPARATE database, oddsportal_bt/flashscore_more.db, so the existing backtests that read every league in
flashscore.db are not changed by the new leagues.
Seasons: 2022/23 -> now (calendar-year leagues 2022 -> 2026). Resumable; each season is retried up to 3 times.

  python collect_fs_more.py              all leagues below
  python collect_fs_more.py status       matches per league and season
"""
from __future__ import annotations

import sqlite3
import sys
import time
from pathlib import Path

from flashscore_client import FlashscoreClient

HERE = Path(__file__).resolve().parent
DB = HERE / "flashscore_more.db"
SPLIT = ["2022-2023", "2023-2024", "2024-2025", "2025-2026", "current"]
CAL = ["2022", "2023", "2024", "2025", "current"]   # "current" = 2026 here; the newer feed (goal kicks) is used only for "current"
CAL_DONE = ["2022", "2023", "2024", "2025", "2026"]  # 2026 already finished and "current" is empty (checked 2026-12-20)
LEAGUES = {  # slug: seasons (full goal-kick stats first, then the older feed's ~10 fields)
    "england/league-one": SPLIT, "england/league-two": SPLIT, "france/ligue-2": SPLIT, "spain/primera-rfef-group-1": SPLIT,
    "spain/primera-rfef-group-2": SPLIT, "italy/serie-c-group-a": SPLIT, "italy/serie-c-group-b": SPLIT,
    "italy/serie-c-group-c": SPLIT, "turkey/1-lig": SPLIT, "belgium/challenger-pro-league": SPLIT,
    "hungary/otp-bank-liga": SPLIT, "croatia/hnl": SPLIT, "israel/ligat-ha-al": SPLIT, "austria/bundesliga": SPLIT,
    "serbia/mozzart-bet-super-liga": SPLIT, "slovakia/nike-liga": SPLIT, "russia/premier-league": SPLIT,
    "saudi-arabia/saudi-professional-league": SPLIT, "mexico/liga-mx": SPLIT, "south-africa/betway-premiership": SPLIT,
    "egypt/premier-league": SPLIT, "australia/a-league": SPLIT, "thailand/thai-league-1": SPLIT,
    "netherlands/eerste-divisie": SPLIT,
    "sweden/allsvenskan": CAL, "argentina/liga-profesional": CAL, "colombia/primera-a": CAL, "china/super-league": CAL,
    "japan/j2-league": CAL, "usa/mls": CAL_DONE, "brazil/serie-a-betano": CAL_DONE, "finland/veikkausliiga": CAL_DONE,
    # older feed only (corners, shots, fouls, offsides, throw-ins; no goal kicks)
    "england/national-league": SPLIT, "germany/3-liga": SPLIT, "portugal/liga-portugal-2": SPLIT,
    "cyprus/cyprus-league": SPLIT, "ukraine/premier-league": SPLIT, "morocco/botola-pro": SPLIT,
    "indonesia/super-league": SPLIT, "slovenia/prva-liga": SPLIT, "nigeria/npfl": SPLIT, "kenya/premier-league": SPLIT,
    "ghana/premier-league": SPLIT,
}


def status() -> None:
    con = sqlite3.connect(DB)
    for r in con.execute("SELECT league, season, COUNT(*), SUM(stats_source NOT IN ('', 'none')) FROM fs_matches "
                         "GROUP BY 1, 2 ORDER BY 1, 2"):
        print(*r)
    print("total", con.execute("SELECT COUNT(*), SUM(stats_source NOT IN ('', 'none')) FROM fs_matches").fetchone())


def main() -> None:
    c = FlashscoreClient(db_path=DB)
    t0 = time.time()
    for lg, seasons in LEAGUES.items():
        for s in seasons:
            for attempt in range(1, 4):
                try:
                    n = c.collect_season(lg, s, sport="football")
                    print(f"DONE {lg} [{s}]: +{n} ({(time.time() - t0) / 60:.0f} min)", flush=True)
                    break
                except Exception as exc:
                    print(f"WARN {lg} [{s}] attempt {attempt}/3: {str(exc)[:120]}", flush=True)
                    time.sleep(30 * attempt)
    print("ALL DONE", flush=True)


if __name__ == "__main__":
    status() if sys.argv[1:] == ["status"] else main()
