---
name: sportradar-free-history
description: "Sportradar gismo (free, no login) has per-event match timelines for about the last 12 months for every league SportyBet carries - the free A-to-Z stat source"
metadata:
  node_type: memory
  type: reference
  originSessionId: 822fa1be-f9d5-4c0d-b21a-ba14c44b487a
  modified: 2026-12-19T23:35:00.969Z
---

Found on 2026-12-20, when the user asked for free, no-login data sources. The base URL is SR in oddsportal_bt/fb_stats_picks.py; the `sr()` helper caches responses.
- `uniquetournament_seasons/{utid}` lists a competition's seasons. LaLiga is utid 8. The stats_ prefix returns an exception.
- `stats_season_fixtures2/{seasonid}` lists every match in a season with its result.
- `stats_season_meta/{seasonid}` returns the uniquetournament id and statscoverage flags.
- `match_timeline/{matchid}` lists every event with its minute and team: card, corner, goal_kick, throwin, offside, shotontarget, shotofftarget, freekick, goalkeeper_saved, goal, periodscore.
- Retention: timelines exist only for about the last 12 months. In Dec 2026, matches from about Jan 2026 onward had them; older matches return "No such match". The window rolls, so archive timelines going forward or lose them.
- Other free sources: GitHub oladeeayo/open-matchday (75 competitions, but cards and shots in only about 19% of rows), GitHub xgabora/Club-Football-Match-Data (230k matches, half-time goals, corners, odds).
- Sofascore and Flashscore have everything, but their terms forbid scraping.

Related: [[fd-calibration]].

- Tennis (verified 2026-12-21): config_tree_mini/41/0/5 has UTR Men (cat 2516), UTR Women (2517), WTA (6), WTA 125K (871); stats_season_fixtures2/{season} gives set scores; match_detailsextended gives aces/DF/serve/break stats. ~12 months back. Collector: oddsportal_bt/collect_sr_tennis.py -> tracking/tdata/sr_tennis.db. UTR is NOT on Flashscore.
