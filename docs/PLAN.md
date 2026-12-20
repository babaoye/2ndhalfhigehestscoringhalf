# The plan: beat SportyBet's prices, measured, on every market

Written 20 Dec 2026 after the day's review. This replaces picking markets by hand. Every session works from this file.

## 1. What we are trying to achieve

Grow ₦500 by booking only legs that are worth more than SportyBet pays for them, and prove it with real results.

**The one test that decides everything:** `real win rate × SportyBet price > 1` (we use ≥ 1.02 for a safety margin).
- A high win rate alone is not enough. The break-even win rate is 1 ÷ price: at 1.06 a leg must win 94%; at 1.25, 80%.
- Accumulators multiply this. A ticket's expected return is the product of every leg's (win rate × price).

**What went wrong on 20 Dec (measured, `tracking/picks_log.csv`):**
- 83 settled Tier 1 legs won 72 (86.7%; the backtests said 90.4%). Their average price was 1.06, so each lost money.
- 40–48 such legs went on one ticket, so the ticket was almost sure to lose.
- 9 legs with no recorded backtest went on Tier 1 tickets and won 5.
- Tier 2: 77 legs won 76.6% at an average price of 1.25, which needs 80%.

**Fixes already live:**
- The value gate in `book_batch.book()` and `longshot.py` (CLAUDE.md rule 8).
- Legs with no backtested win rate are never booked.

**Honest maths on the target:**
- ₦200M is 400,000 times ₦500. With a real 5% edge per leg (about 83% wins at 1.27), one ticket would need about 54 legs to reach that, and it would win about 1 time in 25,000.
- An edge makes money over many bets, not in one ticket. The plan maximises the edge first; ticket size and staking come after it is proven.

## 2. How we find mispriced legs, without picking

**Main engine: market audit.**
- For every archived SportyBet price, in every sport, market, line and outcome, take SportyBet's own chance and its price.
- Settle the outcome from Sportradar's result for the same match (the SportyBet eventId is the Sportradar match id).
- For each sport × market × line × outcome × price band, report:

  | Column | Meaning |
  |---|---|
  | n | settled outcomes |
  | SportyBet chance | SportyBet's average no-margin chance |
  | real win rate | how often it actually won |
  | return | win rate × average price |

- **A cell where the real win rate beats the price** is a candidate. It becomes a leg type only if the project's usual rule holds on later, held-back weeks: n ≥ 200, and a split into early and late periods where both pass.
- This covers all ~700 market types across all sports automatically. Nothing is picked by hand.

**Second engine: our own models**, on the long free histories we have downloaded. They are kept only where they agree with the audit:
- football: football-data, FootyStats, Flashscore, Sportradar
- hockey: NHL, MoneyPuck
- tennis: tennis-data, TennisMyLife
- darts, cricket, NFL and baseball
- A model leg must still pass the value gate at the live price.

**Third engine (research-backed): stale prices.**
- Compare SportyBet's price with the margin-free average of sharper bookmakers.
- Kaunitz et al. 2017: 479k football games, +3.5% over 10 years, +8.5% on real money.
- Flag SportyBet prices that are above the fair price.

## 3. Gaps, and how each one closes

| # | Gap | Why it matters | How we close it | Status |
|---|---|---|---|---|
| G1 | SportyBet's past prices | The audit needs them | `sporty_archive.py` twice a day since 20 Dec. From the night of 20 Dec it also stores SportyBet's own chance (`p`) | Collecting. Common markets usable in about 2–4 weeks, rare ones in months |
| G2 | A result for every archived match | Settles every market | `sr_results.py` daily (06:00) + the 12-month backfill `collect_sr_history.py` | Running |
| G3 | **Settlement rules for each market** | Without them a market cannot be audited | Write settlers by family (below), and report what share of prices they cover | **Built 2026-12-20** (football, basketball) |
| G4 | Player stats per match (goals, shots, fouls, passes, cards by player) | Player props are about 35% of football prices and many basketball/NFL prices | Research a free source per sport: Sportradar player stats, nflverse (NFL), NHL API (have), football (to find) | Research: step 3 |
| G5 | Prices close to kick-off | The last price is the sharpest; it tells us whether we beat the market | Add snapshots nearer kick-off (e.g. 13:00 and 19:30 Lagos) | Step 2 |
| G6 | Sharp-bookmaker prices (fair odds) | For the stale-price engine | The Odds API (key in .env, free quota) and OddsPortal pages; check limits first | Step 4 |
| G7 | Understat expected goals | Sharper football goal models | Site down on 20 Dec; `collect_free_gaps.py understat` checks it | Waiting |
| G8 | Darts formats other than the World Championship | More darts legs | Wire leg-format events in `darts_picks.py` | Later |

**Settlement families, in order of price share:**
1. Goals: 1X2, double chance, over/under (match, team, half), both teams to score, handicaps, correct score, HT/FT, multigoals, goal bounds, odd/even, "& over/under" combos.
2. Team stats from the timeline: corners, cards, booking points, offsides, shots, goal kicks, throw-ins, by half.
3. Hockey and basketball by period or quarter; tennis by set and game; volleyball and handball by set or half.
4. Player props, once G4 has a source.

## 4. Build order (each step has a finish test)

1. **Market audit engine + football goal settlers** (`market_audit.py`).
   - Finish test: settles ≥ 95% of archived football prices in the goal family and matches SportyBet's own result on 50 booked legs (`track.py`).
   - **Status 2026-12-20: built, finish test passed.** `sr_settle.py` (rules), `validate_settle.py` (check), `market_audit.py`
     (report). Checked on 1,042 legs SportyBet had already settled: 806 agree, 4 disagree (99.5%), 59 unknown
     (postponed games, bookings). All 4 disagreements are **shots on target**: SportyBet's SOT counts differ from
     Sportradar's, so SOT cells are flagged NOISY. Basketball: 170 of 170 agree. Prices settled on day 1:
     football 141,000 (54%; the rest is player props, goalscorers, HT/FT correct score), basketball 31,900 (81%).
     Still unknown on purpose: bookings, 1UP/2UP early payout, goal-minute bands, basketball 2nd-half (OT rule).
     Day-1 reading (one day only, NOT evidence): in the 1.15-1.45 band almost every market type returned -1% to -16%.
     Run `python market_audit.py` then `python market_audit.py --by-market` after each day is saved.
   - Then: team-stat settlers, then the other sports.
2. **Snapshots closer to kick-off** (G5). Finish test: two extra runs a day in the archive log.
3. **Player-stat sources** (G4). Finish test: a free source found and checked for each sport whose props SportyBet lists, or recorded here as unavailable.
4. **Stale-price engine** (G6). Finish test: a daily list of SportyBet prices above the fair sharp price, scored later by the audit.
5. **Weekly audit report** (`reports/market_audit_{date}.json` + a readable summary). New leg types enter `tiers.py` / the pick scripts only from cells that pass on held-back weeks, and only with the value gate.

## 5. Daily rules until the audit has enough data

- Book only legs that pass their backtest **and** the value gate at the live price. Fewer legs per ticket is expected and correct.
- Some days will have no Tier 1 ticket. Say so plainly (rule 7).
- Every booked code is logged with `track.py add`. `track.py report` and this plan's audit decide what stays.
