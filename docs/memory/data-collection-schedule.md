---
name: data-collection-schedule
description: "Daily automatic data collection set up 2026-12-20 (SportyBet prices 09:00/17:00, Sportradar results 06:00) and the project's portability setup (CLAUDE.md, docs/memory, clean git)"
metadata:
  node_type: memory
  type: project
  originSessionId: 822fa1be-f9d5-4c0d-b21a-ba14c44b487a
  modified: 2026-12-20T03:05:08.244Z
---

On 2026-12-20 the user said: "I just want us to get all data we need. We must beat the market, we must always find a way." They approved the following.

Windows Task Scheduler (re-create on any PC with `pwsh -File oddsportal_bt\setup_schedules.ps1`):
- **SportyBet price archive, 09:00 and 17:00 Lagos.** Runs sporty_archive.py and saves every market for games within 14h to tracking/sportybet_archive/.
- **Sportradar results saver, 06:00.** Runs sr_results.py, which saves match_info, timeline and stats for every archived game once it has finished, into tracking/sportradar_results/. It retries unfinished games for 5 days.
- The two join on the same id. After 2–3 months, any SportyBet market can be backtested at real SportyBet prices.
- This is the planned fix for markets with no free price history (volleyball, handball, rugby, goal kicks and so on).

Portability (same day):
- CLAUDE.md is in the project root.
- These memory notes are copied to docs/memory/. Keep both copies in sync when a note changes.
- .gitignore keeps .env, data and _old/ out of git.
- One clean commit, not pushed.
- The API-Football key was moved out of tracking/archive.py and live_paper.py into .env.
- Old October–November material sits in _old/.

The other session's reports are tracking/SPORTYBET_DATA_COVERAGE_REPORT.md and tracking/2026-12-20_DRIFT_REPORT.md.
- Flashscore history (2022–26) has no goal kicks, tackles, woodwork or shots outside the box.
- A missing card row in Flashscore means 0 cards.
- Flashscore's terms forbid scraping. This was flagged to the user.

Flashscore downloads (2026-12-20, the user asked for "all the data_gaps we need from Flashscore"):
- Football is complete: 22 leagues × 2022/23–2026/27 in oddsportal_bt/flashscore.db. Top up with `flashscore_client.py collect-all --seasons current`.
- Darts (B11) collector: oddsportal_bt/collect_darts_fs.py -> tracking/darts/darts_fs.db. PDC TV majors + Players Championship 1–34, from 2017/18 (Flashscore keeps no older darts stats).
- Darts stats need GraphQL `dts` with providerId=7 (football uses 101), and players are matched by the feed's JA/JB ids, not PX/PY.
- Target markets: SportyBet Total 180s (lines 3.5–9.5), player total 180s (0.5–6.5), 1st set total legs. Not backtested yet.
- Darts download finished 2026-12-20: 67,800 matches (TV 5,947, Players Championship 33,343, MODUS 2020–26 28,510). But 180s, averages and checkouts exist for only about 5,900 (TV majors + MODUS 2020). Players Championship and MODUS 2021+ have legs only. has_stats=1 in darts_fs.db means "any stat row", not "has 180s". Flashscore result feeds need more than 30 pages for it.
- Other free gaps fetched by oddsportal_bt/collect_free_gaps.py: MoneyPuck shots 2015–26 (tracking/moneypuck/), TennisMyLife ATP main tour 2018–26 with serve stats, nflverse 2025 weekly player stats (file renamed by nflverse to stats_player_week_2025.csv).
- Understat was down on 2026-12-20, so B3 is still open.
- Baseball (user asked 2026-12-20): oddsportal_bt/collect_baseball.py -> tracking/baseball/, MLB + winter leagues (LMP, LVBP, LIDOM, ABL) 2015–26, 41,373 games with inning scores. SportyBet baseball lines looked 50/50-only in the off-season census.

- 2026-12-20 evening (user asked): Sportradar 12-month football backfill started with oddsportal_bt/collect_sr_history.py -> tracking/sportradar_history/ (22 leagues first, then 120 more). WTA serve stats were added (tdata/tml/{YYYY}_wta.csv). Extra Flashscore football leagues are handled by the other session's collect_fs_more_leagues.py, which writes into flashscore.db. Watch: backtests that read every league in flashscore.db will change.
Next tests the user wants pursued:
- NHL player props (data on disk).
- Goal kicks from the 5,093 cache_sr files.
- Flashscore football stats, compared against Sportradar first.

Related: [[calculated-risk-plan]], [[fd-calibration]], [[sportradar-free-history]].

**Market audit (built 2026-12-20, docs/PLAN.md step 1):** `oddsportal_bt/market_audit.py` joins the price archive with
sportradar_results and settles via `sr_settle.py` (football + basketball). Checked against SportyBet's settled legs:
99.5% agree; shots-on-target is the only market that disagrees (SportyBet's SOT source differs from Sportradar's), so
SOT is flagged NOISY. Run `python market_audit.py` then `--by-market` daily. Cells need weeks of days before any tier use.

- **SportyBet halftime logger, every 5 minutes (added 2026-12-23).** ht_logger.py runs under pythonw, so no window opens. For every live game at halftime with a score of 0-0, 1-0 or 0-1, it saves SportyBet's full live market list and Sportradar's 1st-half stats (tracking/ht_live/), then fills in the 2nd-half result once the game ends. Purpose: the Flashscore (110k games) and Sportradar (21k games) data agree on the halftime 2nd-half goal rates (HT 0-0 -> 2H goal about 74%; with 1H xG >= 1.5 about 82-83%), but we had no SportyBet halftime prices. Check it with `python ht_logger.py status` after 2-3 weeks.
