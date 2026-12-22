# Table tennis, snooker and futsal: backtest and live picker (21 Dec 2026)

Scripts (run them from `oddsportal_bt/`):
- `minor_sports_backtest.py` runs the backtest and writes `reports/minor_sports_calib.json`.
- `minor_sports_picks.py` finds live legs and writes `reports/extra_picks_minor_{date}.json`.

Data: Flashscore, stored in `tracking/fs_sports/fs_sports.db`. Each model uses prior matches only. TRAIN is the earliest 65% of each sport's matches and TEST is the latest 35%.

Pass rule:
- **Tier 1:** every band from the threshold up wins at least 82% with at least 200 games. The TEST games of those bands, pooled, must number at least 100 and also win at least 82%.
- **Tier 2:** the same rule at 78%.
- A band that no game ever reached is skipped. A band with 1 to 199 games blocks the market.

## 1. What SportyBet actually offers at short prices (1.20 to 1.45)

I checked the live API and the price archive for 20 and 21 Dec (436 table-tennis, 13 snooker and 12 futsal events).

| Sport | Short-priced markets | Everything else |
|---|---|---|
| Table tennis | 1st-game total points: Over 17.5 and Under 19.5, at about 1.40 on almost every game. 1st-game handicap: +2.5 or +3.5 for either player, at 1.32 to 1.45. Match winner favourite, in about 25% of games. | Match points handicap and match total points have one line each, priced about 1.80/1.80. 1st-game winner is almost never short. |
| Snooker | Winner favourite, sometimes. Total frames Under 4.5 in best-of-5 matches (Championship League), at about 1.42. | Total frames and frame handicap have one 50/50 line each. 1st-frame winner can't be tested (we have no frame order). |
| Futsal | 1X2 favourite (regular time), sometimes priced 1.17 to 1.30. | Over/Under has one 50/50 line. Double Chance appears in the rules but was not offered on any event we saw. |

## 2. SportyBet settlement rules (read from sportybet.com/ng/help?nav=sports)

- **Table tennis:** if a player retires, all undecided markets are void. An unfinished match makes undecided markets void.
- **Snooker:** retirement or disqualification makes undecided markets void. An unfinished match is void.
- **Futsal:** every market except half-time, overtime and penalty markets is settled on **regular time only**. The 1X2 says "Overtime not included".
- So the backtest drops retired, walkover and awarded matches, and settles futsal on the two halves.

## 3. Data checks

| Sport | Matches kept | Dropped | Notes |
|---|---|---|---|
| Table tennis | 167,279 best-of-5 matches, from Mar 2020 to **9 Jun 2024** | 687 walkover, 217 awarded, 30 retired, 96 with no set scores, 14 duplicates, 1 where the sets didn't add up | Set scores add up to the final score. Players are identified by their Flashscore player id: 3,099 players. |
| Snooker | 36,296 matches, 2016–2026 | Walkovers, awarded matches, Shoot-Out and 6-red | 610 drawn best-of-4 group matches are used for ratings only. |
| Futsal | 10,679 matches in 5 leagues (Russia, Spain, Japan, Portugal, Czechia), 2016–2026 | 381 old matches with no half scores | The two halves add up to the regular-time score in every match kept. Overtime and penalty games are settled on regular time. |

**Table tennis: Flashscore stopped covering these leagues on 9 June 2024.** This affects Setka Cup, TT Cup and Czech Liga Pro alike, so we have **no current player ratings**.

Sportradar can't fill the gap:
- It does not carry the Setka Cup at all; SportyBet's Setka event ids are not Sportradar ids.
- For TT Cup and Liga Pro it gives no seasons or player history.

The snooker and futsal samples were too small at first, so I downloaded the 2016–2021 seasons with `collect_fs_sports.py collect --sport X --from 2016`.

## 4. Backtest results

Each cell shows the real win rate for all games, then the rate on TEST games only, by our model's chance band.

| Market | 0.70 | 0.75 | 0.80 | 0.85 | 0.90+ | Verdict |
|---|---|---|---|---|---|---|
| **Snooker winner favourite** (frame Elo, K=4) | 72.3% n=2893 / T 72.5% | 75.4% n=2251 / T 76.5% | 81.6% n=1721 / T 80.4% | 85.4% n=1191 / T 83.4% | 91.9% n=801 / T 94.7% | **Tier 1 from 0.85** (TEST 88.3%, n=814). Tier 2 from 0.80. |
| Snooker: no deciding frame (all formats) | 77.0% | 78.7% | 84.1% n=2629 / T 84.0% | 91.2% n=1088 | 90.8% n=412 | Tier 1 from 0.80, but SportyBet offers this line only in best-of-5 ↓ |
| Snooker best-of-5 Under 4.5 | 92.1% n=164 | 96.1% n=51 | n=11 | n=1 | – | **Fails: too few games.** The model rarely gets above 0.70 here. |
| **Futsal 1X2 favourite (regular time)** | 75.6% n=738 | 77.5% n=614 | 86.6% n=461 / T 88.0% | 91.0% n=344 / T 85.5% | 96.4% n=549 / T 96.7% | **Tier 1 from 0.80** (TEST 91.7%, n=374) |
| Futsal Double Chance, favourite or draw | 75.9% | 81.4% | 88.0% n=1140 | 90.2% n=906 | 96.9% n=1248 | Tier 1 from 0.80, Tier 2 from 0.75. **Not offered on SportyBet now.** |
| Table tennis winner favourite (Elo, K=16) | 70.6% n=6051 | 74.8% n=2873 | 80.3% n=1256 / T 80.1% | 86.1% n=359 / T **79.8%** | 93.0% n=43 | **Fails.** Elo is over-confident at the top (TEST: 87% predicted, 80% real). |
| Table tennis 1st game: favourite +3.5 | – | 76.7% n=104k | 81.6% n=21.5k / T 80.8% | 86.0% n=1290 / T 85.7% | (none) | Tier 1 from 0.85 with Elo as the input. Tier 2 from 0.80. |
| Table tennis 1st game: favourite +2.5 | 71.7% | 77.1% | 80.4% n=1923 / T 80.1% | – | – | Tier 2 from 0.80 only |
| Table tennis 1st game: Under 19.5, Over 17.5, underdog +2.5/+3.5, favourite wins game 1 | 67–74% | – | – | – | – | **Fail.** They never reach 0.80. These are coin-flip-like markets priced at about 1.40, matching their base rate of about 65–70%. |

Comparison with SportyBet's own prices: we have no historical SportyBet prices for these sports; the archive starts on 20 Dec 2026. Live on 21 Dec:
- **Table tennis 1st-game markets:** when we feed in SportyBet's own winner chance, our TRAIN mapping lands within 1 to 2 points of SportyBet's price on every line. SportyBet prices game 1 correctly, so **there is no edge to find**.
- **Snooker:** our chance differs from SportyBet's by up to 10 points either way, but no favourite reached 0.85.
- So I can't show that any model here beats SportyBet. The passes above prove win rates, not value.

## 5. The live picker (`minor_sports_picks.py`)

It scans today's and tomorrow's SportyBet events. A leg qualifies only if:
- its band passed the backtest,
- its own band has at least 200 games,
- the price is at least 1.20,
- our chance minus SportyBet's chance is between 0 and 15 points.

How each sport is handled:
- **Snooker:** players are matched strictly by full-name words, using the Flashscore name slug. The format comes from SportyBet's "bestof:K" correct-score variant.
- **Futsal:** teams are matched inside the 5 backtested leagues only. Other leagues, such as Hungary NB I, are skipped.
- **Table tennis:** only the 1st-game markets are used, with SportyBet's no-margin winner chance as the input instead of our Elo. That input was not the one backtested, so **these legs are capped at Tier 2**. Winner legs are never picked.

**21 Dec 2026 run: 0 legs.**
- 128 table-tennis, 6 snooker (Championship League) and 3 futsal (Hungary only) events were scanned.
- 365 outcomes had a model chance below 70%. 3 were below SportyBet's own chance. 1 was in a band that didn't pass. 3 futsal games were in a league we have no data for.

To do:
- Russian Superliga futsal games on 23–25 Dec may produce favourite legs.
- Table tennis needs a current free results source before any rating-based leg is possible.
