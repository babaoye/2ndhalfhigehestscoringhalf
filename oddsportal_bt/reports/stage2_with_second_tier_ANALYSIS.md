# Stage 2: what the data says (written 2026-11-09 12:30)

**Data:** 14,600 football games across 30 leagues: the 12 top leagues plus 18 second-tier ones (Championship, League One/Two, LaLiga2, Serie B, 2. Bundesliga, Ligue 2, Eerste Divisie, Liga Portugal 2, Austria, Switzerland, Denmark, J1, J2, MLS, Brazil, Argentina, NPFL). It covers last season and this season, with all ~7 markets per game. Basketball is unchanged from stage 1 (this season only); stage 3 adds 4 seasons.

**How to read this:**
- "Expected" is the win rate the sharp bookmakers' price implies.
- "Holds up" means the bet won more often than expected in **both halves** of the data and in **both seasons**.
- ROI is the profit per 1 unit staked at the average bookmaker price. "Best price" means the highest odds among the ~10 books for that game.

## Verdict in one line
With almost 3× more games, the picture from stage 1 is confirmed. Your popular rules win more often than the odds suggest, but not by enough to beat the bookmaker's margin, so they lose about 3–4% per bet. A few narrow, high-probability bets are slightly profitable in both seasons, and mostly only at the best price.

## Bets that held up in BOTH seasons and BOTH halves

| Bet | Last season: won vs expected (bets), ROI avg / best price | This season | 
|---|---|---|
| **1H Over 0.5 only when sharp books say 80%+** | 85.5% vs 82.0% (415), **+1.3% / +3.2%** | 86.1% vs 82.4% (339), **+1.1% / +3.5%** |
| **Home win at 80–90%** | 90.1% vs 83.8% (121), +4.4% / +6.5% | 89.8% vs 84.0% (59), +3.0% / +5.4% |
| Match favourite at 70–90% | 79.0% vs 76.2% (629), +0.1% / +2.3% | 82.0% vs 76.9% (255), +3.3% / (best price distorted by one bookie) |
| FT Over 0.5 at 80–90% | 89.2% vs 87.0% (2,053), −1.7% / +0.4% | 90.5% vs 86.9% (409), −0.3% / +2.0% |
| Double chance 1X at 90%+ | 95.2% vs 92.4% (330), 0.0% / +1.3% | 95.1% vs 92.6% (143), −1.0% / +0.6% |

- **The most interesting result is a narrower version of your own 1H Over 0.5 rule.** Taking it only when the sharp price says 80%+ (odds about 1.17–1.21) made a profit in both seasons, even at average odds. Your current version, 70%+ by the average bookie, loses 3.3%.
- None of these passes the strict "can't be luck" test on its own yet; the samples are a few hundred bets each. Stage 3 adds 4 seasons, which will confirm or kill them.
- **Double chance 12 at 80–90%** looked good in stage 1. With second-tier leagues added it is only break-even at the best price (0.0% / +0.2%). Dropped.

## Your rules on 14,600 games (average price, both seasons)

| Rule | Bets | Won vs expected | ROI single | ROI 3-leg acca |
|---|---|---|---|---|
| 1H Over 0.5, bookies ≥70% | 6,742 | 75.7% vs 74.2% | **−3.3%** | −10.0% |
| 2H Over 0.5, bookies ≥75% | 8,148 | 82.6% vs 79.6% | **−3.5%** | −9.9% |
| FT Over 1.5, bookies ≥70% | 10,774 | 78.9% vs 77.7% | **−3.6%** | −10.2% |
| Double chance most-likely ≥75% | 7,710 | 82.9% vs 81.2% | **−2.8%** | −7.4% |
| Under 3.5 ≥70% | 7,076 | 77.0% vs 76.0% | −3.8% | −11.0% |
| Under 4.5 ≥70% | 13,749 | 86.0% vs 83.7% | −2.2% | −5.6% |
| Home win 55–75% | 2,871 | 64.5% vs 62.3% | −1.4% | −2.7% |
| BTTS Yes ≥60% | 2,639 | 64.0% vs 63.7% | −5.0% | −16.7% |

These results are now very solid: thousands of bets each, and the losses are far too consistent to be bad luck.

### Where your rules do best and worst

| Rule | Best leagues (ROI) | Worst leagues (ROI) |
|---|---|---|
| 1H Over 0.5 | Scotland +4.3%, J2 +3.7%, Eredivisie +2.0%, Austria +1.7% | Premier League −8.0%, Champions League −8.0%, Liga Portugal −8.4% |
| 2H Over 0.5 | J1 +2.3%, Serie B +2.0%, Turkey +0.2% | Scotland −6.3%, Premier League −7.1%, Brazil −11.6% |
| Over 1.5 | Brazil +3.6%, Serie B +3.2%, Argentina +2.4% | Ligue 1 −9.7%, Ligue 2 −9.1%, Liga Portugal 2 −13.4% |
| Double chance | Turkey +2.5%, Brazil +2.5% | Eredivisie −7.7%, J1 −8.3%, Liga Portugal 2 −9.8% |

- League samples are 100–400 bets, so the best-league numbers are not proven. They are worth re-checking in stage 3.
- **The Premier League is consistently the worst place for these goal rules.**
- **NPFL double chance** wins 89.6% vs 83.7% expected but still loses 1.4%, because Nigerian league odds carry a bigger bookmaker margin.

## Basketball (unchanged, this season only)
1H Over at the main line: 47.1% won vs 50% expected, **−12% ROI**. Full-game Over −11%. Unders are near break-even. Stage 3 adds 4 seasons.

## What this means for betting now
1. **Stop blanket 1H/2H Over 0.5, Over 1.5 and DC accumulators.** Over 14,600 games they lose about 3–4% per single and about 10% per 3-leg ticket.
2. **Candidate to watch:** 1H Over 0.5 only when the sharp-implied chance is 80% or more, taken at the best price available. Small stakes only until stage 3 confirms it.
3. **Avoid** Premier League and Champions League goal-line bets, and basketball 1H Overs.

Next report: `stage3_four_seasons.txt` (4 seasons of top football and basketball).
