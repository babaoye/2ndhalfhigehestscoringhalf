# Archive plan: the data needed to cover every SportyBet market, A to Z

Written 2026-12-20, from the full census in `SPORTYBET_MARKETS.md`. That census covers 21 sports, about 900 market types and every market listed.
This file says what we must save, where it goes and what collects it, so that any SportyBet market can be backtested.

## 1. Why we need our own archive

Free history sites (football-data, FootyStats, OddsPortal, Cricsheet and others) record only a few markets: results, 1X2, O/U 2.5 and some team stats. SportyBet offers about 900 market types, and most of them have no free history anywhere.

The way around this:

1. **Save SportyBet's own prices** for every market before each game (`sporty_archive.py`).
2. **Save the result details** of the same game afterwards from Sportradar. SportyBet event IDs are Sportradar match IDs, so the two join directly.
3. After a few months, **price + result = our own backtest for every market**, scored at the exact prices SportyBet offered.

Sportradar keeps only about 12 months of history. Anything we don't save is lost.

## 2. What to archive (all sports)

| # | What | Script | Folder | When | Status |
|---|---|---|---|---|---|
| A1 | Every market and price for games starting within 14 h, every real sport | `oddsportal_bt/sporty_archive.py` | `tracking/sportybet_archive/YYYY-MM-DD/HHMM_<sport>.jsonl.gz` | 2× a day (09:00, 17:00 Lagos) | **Running** since 2026-12-20: Windows tasks "SportyBet price archive 0900" / "1700" (`run_sporty_archive.cmd`, log `sporty_archive_log.txt`). Check: `python sporty_archive.py status` |
| A2 | Result details for every archived game: score, half scores, timeline (goals, cards, corners by minute), team stats | `oddsportal_bt/sr_results.py` via Sportradar `match_detailsextended` + `match_timeline` | `tracking/sportradar_results/YYYY-MM-DD.jsonl.gz` | Daily 06:00, retries unfinished games for 5 days | **Running** since 2026-12-20: Windows task "Sportradar results saver 0600" (`run_sr_results.cmd`, log `sr_results_log.txt`). Check: `python sr_results.py status` |
| A3 | SportyBet LIVE prices at halftime for every 0-0 / 1-0 / 0-1 game (all markets: 52 highest scoring half, 90 2H totals, 91/92 2H team totals ...) + Sportradar 1st-half stats; 2nd-half result filled once the game ends | `oddsportal_bt/ht_logger.py` | `tracking/ht_live/ht_{date}.jsonl.gz` + `ht_log.csv` | Every 5 minutes, all day | **Running** since 2026-12-23: Windows task "SportyBet halftime logger" (pythonw, log `ht_logger_log.txt`). Purpose: test the HT 0-0 / 1-goal 2H-goal rates (reports/hsh_flashscore_bt.txt) against SportyBet's real live prices. Check: `python ht_logger.py status` |
| A3 | Market list census (what SportyBet offers, how short the prices are) | `oddsportal_bt/sporty_census.py` | `tracking/SPORTYBET_MARKETS.md`, `oddsportal_bt/reports/sporty_census.json` | Monthly | Done 2026-12-20 |
| A4 | Settled picks and tickets | `tracking/track.py` | `tracking/picks_log.csv` | Every booking | Running |

**Disk:** a snapshot is about 5–20 KB per game (compressed). About 1,500 real games × 2 runs a day ≈ 30–60 MB a day, or 1–2 GB a month. Football is most of it.

**Two rules:**
- Virtual sports (vFootball, eSoccer, eBasketball, eTennis) are not archived. They are random simulations and never Tier 1.
- Simulated "SRL" copies of real leagues are skipped.

## 3. Sport by sport

"Tier 1 potential" = markets where SportyBet prices at least one selection between 1.15 and 1.45 in ≥30% of games. A Tier 1 leg can only come from these.

### American Football: 59 games, 43 market types, 9 with Tier 1 potential
- **Short-priced markets:** winner, 1X2, HT/FT, 1st-half DNB/1X2, player touchdowns and player yards.
- **Need:** final and quarter scores, plus player stats.
- **Free source:** nflverse, already in `tracking/nfl`.
- **Archive:** A1 + A2.
- **Status:** downloaded, not tested.
- **Next:** test 1st-half DNB and favourite winner against our A1 prices.

### Baseball: 1 game (off-season), 3 market types
- Nothing to do until the MLB season (April). Re-census in March.

### Basketball: 278 games, 111 market types, 20 with Tier 1 potential
- **Short-priced markets:** handicap ladders, total ladders, half markets.
- **Status:** our earlier totals and favourites tests FAILED out of sample.
- **Archive:** A1 + A2 only. No new source is needed.
- **Next:** retest when A1 holds 3+ months, since the ladders offer lines far from 50/50.

### Boxing: 25 games, 3 market types, 2 with Tier 1 potential
- **Short-priced markets:** total rounds O/U, goes the distance.
- **Need:** fight results with method and round.
- **Source:** Wikipedia fight records. BoxRec needs a login, so don't use it.
- **Archive:** A1 + A2. **Status:** not tested; few fights.

### Cricket: 31 games, 76 market types, 17 with Tier 1 potential
- **Short-priced markets:** both teams to score X, over-range totals, player runs, run outs, ducks.
- **Need:** ball-by-ball data.
- **Source:** Cricsheet, already in `tracking/cricket` (12,804 matches).
- **Status:** "Both teams to score X" tested and wired. The edge is mainly IPL (March–May).
- **Next:** a run spread per competition; test the over-range totals and run outs.

### Darts: 32 games, 25 market types, 8 with Tier 1 potential
- **Short-priced markets:** total 180s (team and match), total sets/legs, leg handicap.
- **Need:** 180s and legs per match.
- **Free source:** dartsdatabase.co.uk (public tables) or Sportradar results via A2.
- **Status:** not collected. **Archive:** A1 + A2. A2 is the easiest source here.

### ESport Dota: 6 games, 1 market type
- Winner only.
- **Source:** OpenDota API (free).
- **Low priority:** one 50/50-type market.

### Football: 879 games, 396 market types, 188 with Tier 1 potential

| Market family | Data needed | Free source | Folder | Status |
|---|---|---|---|---|
| Goals: DC, AH, O/U, team goals, halves, multigoals, win to nil, clean sheet | FT/HT scores + pre-match 1X2 and O/U prices | football-data, FootyStats | `tracking/fdata`, `tracking/footystats` | Tested + wired (`gap_picks`, `longshot`) |
| "Team or Over/Under" combos, "Draw or Over" | Same | Same | Same | Not tested: same model can price them. **Next** |
| Goal bounds / excluded goals | Scores | Same | Same | Skip: rarely 82% |
| Corners FT | Corners per team | FootyStats | `tracking/footystats` | Tested + wired |
| Corners 1H, corner handicap | Corners per half | Flashscore (other session), A2 timeline | `oddsportal_bt/flashscore.db`, A2 | Waiting on data |
| Cards / bookings / booking points | Yellow and red per team and half | FootyStats, Sportradar | `tracking/footystats`, A2 | Tested + wired; 1H match bookings Over FAILED |
| Shots on target FT | SOT per team | FootyStats, Sportradar | Same | Tested + wired |
| Total shots | Shots INCLUDING blocked | Sportradar (on + off + blocked) | A2 | Tested on the wrong definition: rebuild from A2 |
| Offsides, goal kicks, throw-ins, saves, fouls | Per-team counts by half | Flashscore, A2 | `flashscore.db`, A2 | Not tested; fouls weak |
| Penalty awarded, sending off, header goal | Event timeline | A2 | A2 | Not tested |
| Player props (passes, tackles, shots) | Player stats + lineups | Sportradar lineups | A2 | Not planned: rarely 82% at 1.20+ |

### Futsal: 6 games listed, no real ones sampled (all simulated)
- Re-census in a month.

### Handball: 43 games, 13 market types, 3 with Tier 1 potential
- **Status:** the form model is honest, but SportyBet offers only single 50/50 lines. Not wired.
- **Source:** OddsPortal results (`oddsportal_bt/op_backtest.db`).
- **Archive:** A1 + A2, to find out whether any short-priced lines appear.

### Ice Hockey: 146 games, 28 market types, 15 with Tier 1 potential
- **Team and match totals:** wired (`hk_tier`).
- **GG, AH home +1.5, DC 1X:** passed, not wired. **Next.**
- **Player shots, points, saves:** need NHL player box scores. Downloaded: `tracking/nhl/nhl_boxscores.db`, 3,936 games 2023/24–2025/26 with skaters and goalies. Not tested yet.
- **Archive:** A1 + A2.

### MMA: 12 fights, 3 market types
- Winner only short-priced.
- **Source:** UFCStats.com (free).
- **Low priority.**

### Rugby: 26 games, 24 market types, 14 with Tier 1 potential
- **Short-priced markets:** handicap ladders, 1st-half AH, DC, DNB.
- **Data on disk:** OddsPortal results (1,071 matches).
- **Status:** the odds-based tests are untrusted (closing prices look in-play). The A1 archive is the fix: true pre-match SportyBet prices.
- **Next:** retest after 2–3 months of A1.

### Snooker: 1 game, 4 market types
- Winner only.
- **Source:** CueTracker (free).
- **Low priority.**

### Table Tennis: 120 games, 14 market types, 4 with Tier 1 potential
- **Short-priced markets:** 1st-game total points, point handicap.
- **Need:** point scores per game.
- **Source:** A2 (Sportradar) is the only practical free one.
- **Status:** not collected.

### Tennis: 88 games, 28 market types, 13 with Tier 1 potential
- **Player games Over:** wired.
- **1st set Over 7.5, favourite wins the 1st set, favourite to win a set:** passed, not wired. **Next.**
- **Underdog to win a set:** FAILED.
- **Source:** tennis-data, TennisMyLife, in `tracking/tdata`.
- **"Match to end X:Y"** (set score): same data, not tested.

### Volleyball: 109 games, 44 market types, 17 with Tier 1 potential
- **Short-priced markets:** total sets, "will there be a 4th/5th set", set winners.
- **Data on disk:** OddsPortal set scores (3,872 matches).
- **Status:** the odds-based tests are untrusted (in-play closing prices).
- **Next:** retest the set markets with A1 prices; the form model needs no odds.

### Virtual sports (eBasketball, eSoccer, eTennis, vFootball)
- Random simulations. Never Tier 1, never archived.

## 4. Order of work

1. ~~Schedule A1~~ **Done 2026-12-20** (09:00 and 17:00 daily).
2. ~~Build and schedule A2~~ **Done 2026-12-20** (06:00 daily). Also: extract goal kicks from the 5,093 `cache_sr/match_detailsextended_*.json` already on disk.
3. **Wire the passes that are waiting:** hockey (GG, AH +1.5, DC 1X) and tennis (1st set Over 7.5, favourite markets).
4. **Football "team or over" combos and total shots** (from A2, correct definition).
5. **After 2–3 months of A1 + A2:** retest volleyball, rugby, handball, basketball ladders, darts 180s and table tennis points at real SportyBet prices.
6. **Monthly:** rerun `sporty_census.py`; check what's new.

## 5. Rules that don't change

- Check SportyBet's offered lines and prices BEFORE modelling. A single 50/50 line can't make a Tier 1 leg.
- **Pass:** every band from the threshold up wins ≥82%, n ≥200, and the TEST part alone ≥82%.
- A league not in our backtest data is capped at Tier 2.
- **Free sources only.**
  - No logged-in downloads, no passwords.
  - Flashscore forbids scraping in its terms: the user's call.
