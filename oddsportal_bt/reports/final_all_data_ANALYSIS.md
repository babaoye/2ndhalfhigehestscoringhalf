# Final data (pipeline3 sweep, 2026-11-13 14:43) - analysis

The final sweep only added a handful of games compared with stage 3 (for example Argentina +1, LaLiga2 +3, Serie B +a few).
About 170 football games still have no odds because OddsPortal returns empty replies for them. That is under 1% of 23,700.
Basketball has 14,343 of 14,344 games with full odds.

Nothing changes from the stage 3 analyses:
- Football: back the match favourite when the sharp chance is 70-90% (see `stage3_football_4seasons_ANALYSIS.md`).
  It is the only rule that held in every season. The user's 1H/2H Over 0.5, Over 1.5 and Double Chance rules lose 2-4% per bet in every season.
- Basketball: back the away favourite at 80-90% (see `stage3_four_seasons_ANALYSIS.md`).
  1H Overs lose in every season (about -4% to -11%). Every other total and handicap loses too.

Data collection is finished. New bets now come from `apif_picks.py` (football, Pinnacle odds via API-Football)
and `apib_picks.py` (basketball, API-Basketball), with the old OddsPortal-based finders as a backup.
