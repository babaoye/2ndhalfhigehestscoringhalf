# Goal kicks backtest (20 Dec 2026)

Markets: 900622 Goal Kicks O/U (match), 900623 Home Team, 900624 Away Team, 900661 1st Half Goal Kicks O/U.
Script: `oddsportal_bt/gk_backtest.py` (`fetch` downloads, `sporty` checks SportyBet live, no argument runs the test).
Results: `oddsportal_bt/reports/gk_calib.json`. Live SportyBet check: `oddsportal_bt/reports/gk_sporty_check.json`.
Nothing is wired into the picks scripts and TESTED_MARKETS.md was not changed.

## Short answer
- **On the lines SportyBet really offers, two cells pass Tier 1: Away Over 5.5 and Home Under 10.5, both from a model chance of 0.80.**
  Several other lines pass too, but SportyBet did not offer them on 20 Dec.
- **The match total fails on the lines that carry 1.20+ prices.** Over 13.5 really wins 78.6% at a model chance of 80–85%.
  Under 19.5 wins 83–86%, but its 0.90+ band has only 98 games, so it misses the 200-per-band rule.
- **First-half goal kicks fail** for both Tier 1 and Tier 2.
- **In practice this market gives almost no legs.**
  - SportyBet carries it on only about 4 of 171 upcoming games in our 22 leagues: big EPL, LaLiga, Bundesliga and Serie A games on match day.
  - Prices of 1.20 or more appear only at the ends of the match-total ladder.
  - At those prices our model never reached 0.80 on the 4 live games, and it agrees with SportyBet's own chance to within about 3 points on average.
  - So on 20 Dec, **0 legs qualified**.

## Data (Sportradar, which SportyBet settles on)
- Source: `cache_sr/match_detailsextended_{id}.json`, free and with no login, 22 FS_LG leagues. 4,404 files were downloaded on 20 Dec, adding to the 5,147 already cached.
- Sportradar serves these files only for about the last 12 months. EPL 6 Dec 2025 was missing and 27 Dec 2025 was present, so the sample runs **20 Dec 2025 – 20 Dec 2026**.
- 7,138 league games have goal kicks. Of these, 5,676 could be predicted (both teams with 6 or more earlier games).
  - TRAIN: 3,688 games, up to 2026-09-20.
  - TEST: 1,988 games, after that date.
- Checks done instead of assumptions:
  - Key `121` is named "Goal kicks", and the script asserts the name.
  - `goalkicksperiod` is "1st half/2nd half". 1st half + 2nd half = full time in 7,126 games. The 15 games where they differ were dropped from the 1H test.
  - 458 matches had no goal-kick stat and 5 had 0–0 goal kicks (not collected). All were dropped.
  - Sportradar averages 16.1 goal kicks per match (home 7.5, away 8.6) and 7.6 in the first half. SportyBet's main lines are 15.5–16.5 for the match and 7.5 for the first half, so both are counting the same thing.
  - The settlement of a real SportyBet goal-kick bet was not checked against Sportradar. Treat that as unverified until one booked leg settles.

## SportyBet live check (20 Dec, `gk_backtest.py sporty`)
- **Coverage:** 4 of 171 upcoming 22-league games carry these markets (Chelsea–Villa, Deportivo–Real Madrid, Schalke–Gladbach, Atalanta–Napoli). None appear on games 2 or more days ahead, so the markets seem to open only on match day for featured games.
- **Lines offered:**

  | Market | Lines |
  |---|---|
  | Match | 13.5 – 19.5 (one game had a single 15.5 line) |
  | Home | 6.5 – 10.5 |
  | Away | 5.5 – 9.5 |
  | 1H | 6.5 – 8.5 |

- **Margin:** about 9%. The `probability` fields sum to 1, so they are SportyBet's no-margin chance.
- **Prices of 1.20 or more:**

  | Selection | Price | SportyBet's chance |
  |---|---|---|
  | Match Over 13.5 | 1.27–1.31 | 0.70–0.72 |
  | Match Under 19.5 | 1.21–1.26 | 0.73–0.76 |
  | Match Under 18.5 | 1.34–1.35 | 0.68 |

  The team and 1H markets had nothing shorter than 1.39.
- **Model against SportyBet on those legs:** our chance was 0.71–0.77, below Tier 1's 0.80 everywhere. The largest gap was Over 13.5, where the model said 0.77 and SportyBet 0.70. The backtest says the model's 0.75–0.80 band on Over 13.5 really wins only 75%, so that gap is model overconfidence, not an edge.
- There is no history of SportyBet goal-kick prices, so whether the model beats the price could not be tested historically. Only these 4 games could be compared (104 outcomes).

## Model
- Inputs: each team's earlier league games only, the last 10 with at least 6 required.
  - The average number of goal kicks the team itself took.
  - The opponent's average conceded (the goal kicks its opponents took).
  - The league's running average.
- These are fitted on TRAIN by least squares, separately for home and away. The match total is the sum of the two, and the 1H model is built the same way from first-half numbers.
- Count distribution: negative binomial with its dispersion fitted on TRAIN. The fitted values were home 20, away 25, match about Poisson, and 1H Poisson.
- **Weakness:** the model's expected count varies only about ±1 between games (standard deviation 1.0 for the match, 0.55 for the 1H). Its 80%+ calls therefore land mostly on lines far from the mean.

## Results: real win rate by model band (all games / TEST)
The pass rule: every band from the threshold up must win 82% or more with at least 200 games, and TEST pooled from the threshold up must win 82% or more with at least 100 games. Tier 2 uses 78%.

### Lines SportyBet offered on 20 Dec
| Market | From | n | Real | TEST n | TEST | Verdict |
|---|---|---|---|---|---|---|
| Away Over 5.5 | 0.80 | 3,801 | 85.1% | 1,359 | 83.5% | **Tier 1**. Weak: Belgium 79% (126/159) |
| Home Under 10.5 | 0.80 | 3,672 | 86.9% | 1,246 | 88.4% | **Tier 1**. No weak league |
| Home Under 9.5 | – | 0.80: 989 at 83.3%; 0.85: 406 at 87.2%; 0.90+: **92** at 91.3% | | | | Fails only on the thin 0.90+ band. Not passed |
| Match Under 19.5 | – | 0.80: 1,519 at 83.3%; 0.85: 758 at 85.8%; 0.90+: **98** at 87.8% | | TEST 0.80–0.90: 87% and 83% | | Fails only on the thin 0.90+ band. Not passed |
| Match Under 18.5 | – | 0.80: 577 at 79.0%; 0.85: 114 at 82.5% | | | | **Fail** |
| Match Over 13.5 | – | 0.75: 75.2%; 0.80: 762 at 78.6% (TEST 78%); 0.85: 246 at 87.4%; 0.90+: 49 | | | | **Fail**. Weak in Serie A, J1, Denmark, Poland, Türkiye and Belgium |
| Match Over 14.5 / 15.5 | – | Fewer than 200 games at 0.80+ | | | | Sample too small |
| Away Over 6.5 | – | 0.80: 645 at 81.7%; 0.85: 196 at 84.2% | | | | Fail (0.80 band under 82%) |
| Home Over 6.5 and above, Away Over 7.5 and above, Away Under 8.5 / 9.5 | – | Model rarely reaches 0.80 | | | | Sample too small or fail |
| Home Under 7.5 / 8.5 | – | Fewer than 200 per band at 0.80+ | | | | Sample too small |
| 1H Over 6.5 | – | 0.80: 75 games | | | | Sample too small |
| 1H Under 8.5 | – | 0.80: 63% (27 games) | | | | Fail |

### Lines not offered on 20 Dec (they may appear on other days; the census showed prices down to 1.12)
| Market | From | n | Real | TEST n | TEST | Weak leagues (80%+ calls, under 80%) |
|---|---|---|---|---|---|---|
| Away Over 4.5 | 0.85 (Tier 2 from 0.80) | 4,989 | 90.7% | 1,756 | 89.6% | none |
| Home Over 4.5 | 0.80 | 3,781 | 85.1% | 1,366 | 83.5% | EPL 79% (154/194) |
| Home Under 11.5 | 0.80 | 5,167 | 90.0% | 1,768 | 90.7% | none |
| Away Under 11.5 | 0.80 | 2,788 | 86.7% | 960 | 88.8% | none |
| Match Under 20.5 | 0.75 | 5,100 | 86.9% | 1,721 | 89.2% | Czechia 76% (64/84) |
| Match Over 12.5 | 0.85 (Tier 2 from 0.70, TEST 79.3%) | 1,452 | 85.6% | 579 | 85.7% | **At 0.80+, eight leagues are below 80%**, including the EPL, LaLiga and the Bundesliga, which are where the market is offered. Use only from 0.85 |
| 1H Over 5.5 | – | 0.80 band 79.9%, TEST 75% | | | | **Fail**. Weak in 11 leagues |
| 1H Under 9.5 | – | 0.80: 81.6%; 0.85: 81.0% (189 games) | | | | **Fail** for Tier 1 and Tier 2 |

### First half (900661)
Nothing passes. The model is close to calibrated but never strong enough: 1H Over 5.5 at a model chance of 80–85% really wins 79.9% overall and 75% in TEST.

## Caveats
- **Only 12 months of data.** The TEST period is 3 months (Sep–Dec 2026), and some bands are thin.
- **Rates cover all games, not just those we would pick.** Legs we pick are the ones where SportyBet's price disagrees with the model, so their true rate may be lower. This is the same caveat as the other stat tests.
- **No historical SportyBet prices.** The daily `sporty_archive.py` saver will build them. After 2–3 months, rerun this test against real prices.
- **Supply is the binding limit.** About 4 games a day carry the market, mostly top-4 leagues on match day. The 1.20+ prices sit on match Over 13.5 and Under 19.5, where the model is about 0.75 and agrees with SportyBet. Expect very few Tier 1 goal-kick legs, maybe none on most days.
- If these legs are ever wired in:
  - Use the per-line verdicts in gk_calib.json, never the pooled "ALL" rows.
  - Apply the per-league caps (Belgium for Away Over 5.5, the EPL for Home Over 4.5).
  - Recheck the price and SportyBet's `probability` at booking.
