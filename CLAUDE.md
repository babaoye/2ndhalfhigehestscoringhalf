# SportyBet calculated-risk project

Goal: grow a ₦500 stake toward ₦200M with SportyBet accumulators built **only from legs that passed large
free-data backtests**. The goal is about real win rates, not hope. Read `docs/memory/` before doing anything; it has the history, the
rules the user agreed and every backtest result. Keep those notes up to date when something new is learned.

## The user's standing rules (never break)
1. **Tiers come from quality thresholds only.** A leg is never pushed up to fill a ticket. Tier 1 = real win rate
   ≥ 82% in a large backtest (≥ 200 games per band, TEST period also ≥ 82%). Tier 2 = ≥ 78%.
2. **Tiers are never mixed.** One Tier 1 ticket, one Tier 2 ticket, no game on two tickets.
   (The one exception the user chose: all validated Tier 1 legs, old and new, can go on one combined Tier 1 ticket.)
3. **A leg type or league that no backtest covers is capped at Tier 2.** For football, that means outside the 22 FootyStats leagues (`FS_LG` in longshot.py).
4. Live legs: our chance must be 0–15 points above SportyBet's own, and the price must be ≥ 1.20. Every price is rechecked just before booking.
5. **Free data sources only. Validate everything.** Check SportyBet's real lines and prices *before* modelling a new market.
6. Booking only creates a share code. No money is ever placed by code. Log every booked code with `track.py add`.
7. Say plainly when a day has too few Tier 1 legs. Never lower the bar.
8. **Value gate (user rule 2026-12-20).** A leg is booked only if its backtested real win rate × the live SportyBet price
   ≥ 1.02. Break-even win rate = 1/price, so an 82% leg needs ≥ 1.22 and a 78% leg ≥ 1.29. Enforced in `book_batch.book()`
   (every daily booking script) and `longshot.py --min-ev=`. Evidence: `reports/Proven basketball betting edges.md`.
9. **Chance limit (user rule 2026-12-08, restated 2026-12-22).** A ticket is booked only if its all-win chance (product of
   backtested win rates) is 1 in 4,800 or better. The 500 -> 200M ticket needs odds ~400,000, so pick legs by chance kept
   per unit of odds until 400k, then check the limit. Enforced in `jackpot.py` and `longshot.py --max-chance=`.
10. **SportyBet takes at most 50 selections per ticket** (user 2026-12-22). Never book more than 50 legs. With legs at
   ~1.20-1.30, 50 legs reach only ~100k-135k odds, so a 400k (200M) ticket needs higher-priced Tier 1 legs; say so plainly.

## Privacy and safety
- API keys live only in `.env` (`API_KEYS` = API-Football, `ODDS_API_KEY`). Never print them and never write them into code.
  Scripts read `.env` (see `apif_keys()` in book_favs.py and `_apif_key()` in tracking/archive.py).
- Never ask for or accept the user's FootyStats (or any) login or password. No scripted logged-in downloads.
- Do not touch the user's personal files outside this folder (bank statements, business PDFs and so on in Downloads).
- Leave anything related to saferstake.com alone.
- Ask before deleting or moving anything. Old material goes to `_old/`, never straight to deletion.

## Layout
```
CLAUDE.md          this file
docs/memory/       project knowledge: scorecard, tier plan, every backtest result, data sources
oddsportal_bt/     all code (models, backtests, scanners, booking) + reports/ (daily JSON, *_calib.json)
                   cache*/ op_backtest.db flashscore.db = downloaded data (NOT in git)
tracking/          track.py + picks_log.csv (every booked leg and its result), archivers, docs:
                   TESTED_MARKETS.md  which markets passed or failed and why
                   DATA_GAPS.md       markets not tested yet + where each dataset is stored
                   SPORTYBET_MARKETS.md  A–Z census of every SportyBet market (sporty_census.py)
                   ARCHIVE_PLAN.md    what to save daily so every market can be backtested later
                   fdata/ footystats/ tdata/ cricket/ nhl/ nfl/ archive/ sportybet_archive/ = data (NOT in git)
_old/              retired October–November material (not in git)
```
Run scripts from inside their own folder (`cd oddsportal_bt`); they use relative `reports/` paths.
Note: `import longshot` runs it. Don't import it; run it as a script.

## Daily routine (Lagos time)
```
cd tracking && python track.py settle && python track.py report        # settle yesterday first
cd ../oddsportal_bt
python jackpot.py            # football scan -> reports/booked_jackpot_{date}.json (feeds tiers.py)
python tiers.py              # fixed-threshold tiers -> reports/booked_tiers_{date}.json
python fav_t1.py             # Tier 1 favourites
python fb_stats_picks.py     # football stat legs -> fb_stats_all_{date}.json
python sports_model.py       # hockey (and other sports) -> {sport}_picks_{date}.json
python nhl_props_picks.py --update   # NHL player props (shots 2+, goalie saves) -> nhl_props_picks_{date}.json
python darts_picks.py               # darts 180s legs (PDC World Championship) -> darts_picks_{date}.json
python tennis_model.py       # tennis_picks_{date}.json
python gap_picks.py          # backtest-passed extra football markets
python cricket_picks.py      # T20 legs (IPL season mainly)
python cricket_more_picks.py # T20 'player to score 50: No' legs (Tier 1 from model 0.825; BBL now)
python fb_more_picks.py      # football goal bounds / excluded goals / goals-in-a-row etc. (usually 0: SportyBet prices them fair)
python kalshi_picks.py       # SportyBet legs priced above Kalshi's live chance (TIER 2 only until the disagreement test passes)
python longshot.py 1e12 --tier=1 --book     # Tier 1 ticket
python longshot.py 1e12 --tier=2 --book     # Tier 2 ticket (skips games already on Tier 1)
cd ../tracking && python track.py add <CODE> mixed                    # log each code
python ../oddsportal_bt/tier_status.py      # check live progress of the day's tickets
```
`LS_DATE=YYYY-MM-DD` makes longshot.py read another day's files. Check each script's docstring for options.

## Archiving (see tracking/ARCHIVE_PLAN.md): runs automatically via Windows Task Scheduler
| Task | Time (Lagos) | Script | Saves to | Check |
|---|---|---|---|---|
| SportyBet price archive 0900 / 1300 / 1700 / 1930 | 09:00, 13:00, 17:00, 19:30 | `oddsportal_bt/run_sporty_archive.cmd` → `sporty_archive.py` | tracking/sportybet_archive/ | `python sporty_archive.py status`, `sporty_archive_log.txt` |
| Sportradar results saver 0600 | 06:00 | `oddsportal_bt/run_sr_results.cmd` → `sr_results.py` | tracking/sportradar_results/ | `python sr_results.py status`, `sr_results_log.txt` |
| SportyBet halftime logger | every 5 min | pythonw `ht_logger.py` (no window) | tracking/ht_live/ (every HT 0-0/1-0/0-1 game: all live prices + 1H stats, result filled later) | `python ht_logger.py status`, `ht_logger_log.txt` |

The PC must be on (a missed run starts when it wakes). The tasks live in Windows, not in git: on a new computer
run `pwsh -File oddsportal_bt\setup_schedules.ps1` once to create them.
Prices + Sportradar results join on the same id (SportyBet eventId = Sportradar match id), giving a backtest of ANY
market at SportyBet's real prices after 2–3 months. Sportradar keeps only ~12 months, so days not saved are lost.
`tracking/archive.py` saves API-Football odds weekly (that API keeps them about 7 days).
`python sporty_census.py` monthly (markets change); `--doc` rewrites the .md after editing its KNOWLEDGE rules.

## New computer setup
1. `git clone https://github.com/babaoye/2ndhalfhigehestscoringhalf.git`
2. Install Python 3.10+ and run `pip install -r requirements.txt`.
3. Create `.env` in the project root with `API_KEYS=...` and `ODDS_API_KEY=...` (the user has the keys).
4. Restore the data folders from the user's backup (oddsportal_bt/cache*, *.db, tracking data folders), or re-download
   them with the collect_* / *_backtest scripts. The SportyBet price archive and Sportradar results cannot be
   re-downloaded later, so back up tracking/sportybet_archive/ and tracking/sportradar_results/ regularly.
5. `pwsh -File oddsportal_bt\setup_schedules.ps1` to start the daily data collection.
