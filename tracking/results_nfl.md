# NFL (American football) backtest: results (2026-12-20)

Script: `oddsportal_bt/nfl_backtest.py` (re-runnable; `--live` also scores SportyBet's live NFL selections).
Output: `oddsportal_bt/reports/nfl_calib.json`. Nothing was booked and nothing is wired into the pick scripts.

## Bottom line
- **No NFL leg qualifies for a ticket today, and almost none can in future.**
- SportyBet offers NFL player props as **one main line per player at about 50/50** (Over and Under both about 1.85). There are no alt-line ladders.
- The only short prices (1.26-1.50) are low lines like receptions Over 0.5, passing TDs Under 1.5, anytime TD 1+ for a lead running back, and favourites in the team markets.
- **Live check:** the 18:20 snapshot had 27 NFL games and 153 selections priced 1.20-1.60. The model scored 67 of them (the rest are market types not modelled) and **0 qualify**. A selection qualifies only if it sits in a validated band and our model is 0-15 points above SportyBet. A later re-run, when only 7 games were listed, also gave 0.
- Some prop types pass the backtest when they are pooled over a ladder of lines. That ladder is NOT what SportyBet offers. At SportyBet's real main line, our model almost never reaches 80%. When it does, it sits 15-30 points above SportyBet's own chance, which breaks rule 4.

## What SportyBet really offers (live, 2026-12-20, factsCenter event API)
| Market (id) | Lines | Typical price | Short-price cases seen |
|---|---|---|---|
| Passing yds 914, completions 915, carries 917, rushing yds 918, receiving yds 919 | 1 main line per player | 1.62-1.87 both sides | none |
| Passing TDs 916 | 0.5 / 1.5 / 2.5 (mostly 1.5) | 1.41-2.20 | Under 1.5 for weak QBs at 1.41-1.49 (SB 63-67%); Over 0.5 at 1.43 |
| Receptions 920 | 0.5-7.5, one per player | 1.41-2.70 | Over 0.5 (fringe receivers) at 1.41-1.50; Under 1.5 at 1.41-1.49 |
| Player touchdowns 1235 (1+/2+/3+) | ladder per player | 1+ from 1.26 | lead RB 1+ at 1.26-1.45 (SB 63-74%) |
| Winner incl. OT 219, 1X2 1, 1H DNB 64, 1H 1X2 60, 1Q DNB 302, Race to 10/15/20 230, HT/FT 47, 2H 1X2 83 | single | favourite 1.11-1.50 | yes, for favourites |
| Totals/handicaps/team totals, TD/FG/turnover/sack totals 931-934, odd/even, combos | single ~50/50 lines | 1.6-1.9 | none: not tested |

`probability` on the 50/50 props is about 0.50 at 1.85/1.85, so the margin is about 8%, not the 27% seen on NHL props. Anytime TD carries about 7%.

## Verified settlement rules (SportyBet help page, read headless with a temporary profile, 2026-12-20)
- "Markets do not consider overtime unless otherwise stated." 1X2, 1st half, quarter and HT/FT markets are regulation only. Winner, Race to X and all player markets say "incl. overtime".
- **Player markets: "All offered players are considered as runners."** The American football rules have **no void rule** for a player who does not play, unlike football, basketball and baseball. So a listed player who sits out most likely makes an Over or 1+ bet a LOSER. This is unverified, so treat it as a loss. Book props only after the inactives are announced, about 90 minutes before kick-off.
- Defensive and special-teams players count as "d/st player". A punt-return or defensive TD does **not** count for a listed player. The backtest uses rushing + receiving TDs only.
- Settled on "statistics provided by official associations", which means official NFL stats.
- Abandoned or postponed games are void unless played in the same NFL week (Thursday to Wednesday).

## Stat definitions checked (nflverse vs play-by-play, OT games 2019, 2020 and 2025: 51 games, 618 player-games)
- Weekly receiving, rushing and passing yards, receptions and passing TDs **include overtime**. In all 150 player-games where OT changed a total, the weekly figure matched the total including OT and never the regulation-only figure. This matches SportyBet's "incl. overtime".
- Receiving yards include yards gained after a lateral, which is the official NFL crediting. Two-point plays are excluded.
- A player who played but has no stat row had 0. Snap counts fill these rows, so 924 player-games were filled in 2024 alone. Without the fill, Over 0.5 would have been overstated.

## Method
- Pre-match only: rolling mean of the last 6 and last 16 games played, shrunk to the position mean.
- That mean is adjusted by the opponent's allowed rate (last 16 games, power 0.5) and by the closing implied team points.
- Counts use a negative binomial with dispersion fitted on TRAIN. Yards use the empirical actual/mean distribution from TRAIN.
- Team markets use a logistic on the closing spread (plus the total for Race to X), fitted on TRAIN.
- TRAIN = 2019-2023 (team markets 2009-2023, using play-by-play for quarter and half scores and scoring order). TEST = 2024-2025. The 2026 season to date is an extra out-of-sample check.
- Each player-game is scored at every line of a SportyBet-style ladder. This means the pooled n counts correlated rows, many at lines SportyBet does not offer for that player.

## Results: market by side, at the lines SportyBet actually prices short
| Leg | Verdict | All seasons (from threshold) | TEST 2024-25 | 2026 so far |
|---|---|---|---|---|
| Receptions Over 0.5 | Tier 1 from model 85% | 92.0% (n=16,073) | 92.6% (4,428) | 92.5% (1,569) |
| Receptions Under 1.5 | **FAIL** (bands 80-85%: 78.4%, n=232; 85%+ n<200) | 80.9% (293) | 80.8% (78) | 81.6% (38) |
| Receptions Under 2.5 | Tier 1 from 85% (Tier 2 from 80%) | 88.0% (3,071) | 88.4% (847) | 90.4% (311) |
| Passing TDs Over 0.5 | Tier 1 from 80% | 85.9% (1,465) | 83.3% (390) | 86.2% (152) |
| **Passing TDs Under 1.5** | **FAIL**: the model is badly overconfident (80%+ → 72%) | 72.2% (446) | 70.1% (107) | 67.9% (53) |
| Passing TDs Under 2.5 | Tier 1 from 80% | 87.8% (2,070) | 87.9% (570) | 83.3% (221) |
| **Anytime TD 1+** | **FAIL**: the model never reaches 80% (n=4). At 70-80% it wins only 61% (n=105) | – | – | – |

Pooled over the whole line ladder, the following pass on paper (see nfl_calib.json, which also gives every line):
- Tier 1: receiving yds Over/Under (from 80%), rushing yds Over/Under (80%), carries Over (80%) and Under (85%), completions Over (80%), passing yds Over (85%), receptions Over/Under (85%).
- Tier 2 only: completions Under (79.8% from 80%) and passing yds Under (82.3% from 80% pooled, but the 80-85% band itself is 81.0%).

These are mostly lines far from the player's average, which SportyBet does not offer. **They do not make live legs.**

## Results: team markets (favourites; logistic on closing spread)
Every team market **FAILS**: there are fewer than 200 games per band at 85%+, and some bands fall below 82%.
| Market | 75-80% band | 80-85% | 85-90% | 90%+ | TEST from 80% |
|---|---|---|---|---|---|
| Winner incl. OT | 74.1% (297) | 83.6% (329) | 89.5% (220) | 95.2% (62) | 92.5% (53) |
| 1X2 (regulation) | 78.3% (410) | 84.6% (169) | 85.1% (175) | 92.6% (27) | 94.6% (37) |
| 1st half DNB | 78.5% (219) | 83.3% (72) | 8 games | – | 8 games |
| Race to 20 | 81.5% (362) | 81.9% (177) | 87.2% (125) | 15 games | 93.8% (32) |
| Race to 15 | 80.0% (210) | 83.9% (168) | 36 games | – | 23 games |
| 1H 1X2, 1Q DNB, 2H 1X2, HT/FT, Race to 10 | almost never reach 80% | | | | |
- Winner incl. OT at 80%+ wins 86.9% (n=611), which is close to Tier 1. It fails only on sample size: the 90%+ band has 62 games and TEST has 53.
- Our spread model is about the same as SportyBet's own chance (live gap within ±5 points), so it adds nothing. These are "favourites at fair price" legs.

## Live check, 18:20 snapshot (27 games, weeks 15-16)
- 0 of 67 modelled selections qualify. 17 player selections were skipped: rookies or backups with fewer than 6 games, or ambiguous names (B. Robinson ATL vs B. Robinson WAS), which were skipped rather than guessed.
- The strongest disagreements break rule 4 (more than 15 points above SportyBet), or fall on failed legs:
  - M. Rudolph passing TDs U1.5 @1.53: model 90%, SportyBet 61%, failed leg type.
  - A. Richardson passing TDs U1.5: model 83%, SportyBet 66%, failed leg type.
  - E. Raridon receptions U2.5 @1.55: model 81%, SportyBet 61%. This is Tier 2 band, but 20 points above SportyBet.
  - J. Metchie receptions O0.5 @1.41: model 78%, SportyBet 67%. Below the validated band.
  - C. Hubbard TD 1+ @1.26: model 72%, SportyBet 74%. Failed leg type.
- Favourites (Winner, 1X2, 1H DNB): model and SportyBet agree within about 5 points. None is in a validated band.

## Season state
- 2026 regular season left on 2026-12-20: rest of week 15 (14 games including today's), week 16 (16), week 17 (16) and week 18 (16, ending 10 January).
- After that come 13 playoff games, ending with the Super Bowl in February. So about 75 games remain until next September.
- SportyBet lists prop markets only a few days ahead. On the later re-run only 7 NFL games were listed.

## Caveats
- **Pooled n counts correlated rows:** each player-game is scored at up to 20 lines.
- **Non-playing players:** the backtest uses only players who took part. Under SportyBet's "runners" rule, an inactive listed player is probably a loss, so live Over legs carry extra risk.
- **Starting QB:** the backtest takes the actual starter from nflverse games.csv. Live, the starter must be confirmed.
- **2026 data:** live state uses nflverse 2026 data downloaded on 2026-12-20, through week 14 or 15.

## Data downloaded (tracking/nfl, nflverse GitHub releases, original names)
- stats_player_week_2019-2024 and 2026.csv (2025 was already there).
- snap_counts_new_2019-2026.csv.
- play_by_play_2009-2026.csv.gz (about 330 MB).
- _pbp_game_summary.json: a cache made by the script.
