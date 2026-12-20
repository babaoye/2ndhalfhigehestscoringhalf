# Stage 1: what the data says (written 2026-11-08 19:30)

**Data:** 5,000 football games from the top 12 leagues, last season (2025/26) and this season so far, all with odds from about 10 bookmakers including the sharp ones (Betfair Exchange, BetInAsia). Basketball has 1,217 games, **this season only**. Last season's basketball failed to download during a short internet outage at about 19:00. Stage 3 downloads it again, with 4 seasons, and the downloader now waits out connection drops instead of skipping a league.

**How to read this:**
- "Expected" is the win rate the sharp bookmakers' price implies.
- A bet is only interesting if it wins more often than expected in **both** seasons.
- ROI is the profit per 1 unit staked at the average bookmaker price. "Best price" means the highest odds among the ~10 books.

## Verdict in one line
Nothing in football or basketball yet beats the bookmakers by a margin that is clearly not luck across both seasons. A few low-odds "safe" bets are slightly ahead in both seasons. Everything else that looked good on one season fell apart on the other.

## The handful that held up in BOTH seasons (football)

| Bet | Last season: won vs expected, ROI avg / best price | This season: won vs expected, ROI avg / best price |
|---|---|---|
| Double chance **12** (either team wins) when 80–90% likely | 85.8% vs 83.6% (551 bets), −0.9% / +1.1% | 88.7% vs 84.1% (248), +1.2% / +3.0% |
| Double chance **1X** when 90%+ likely | 96.3% vs 92.7% (245), +1.1% / +2.3% | 96.3% vs 92.9% (108), 0.0% / +1.6% |
| Match **favourite** when 70–90% likely | 79.5% vs 76.8% (497), −0.1% / +2.2% | 83.6% vs 77.7% (195), +4.5% / (best price looks distorted by one bookie, ignore) |

- At the **average** price these are roughly break-even. They only turn a profit at the **best** price across books, about +1% to +3%.
- These are small edges on small samples. Treat them as candidates to re-test on the 4-season data (stage 3), not as rules to bet yet.

## Leads that died when checked on the other season
- **Over 2.5 at 55–70%** (my earlier best lead): +1.2% this season, but **−3.6% over 1,484 games last season**. Dropped.
- **Under 4.5 at 80–90%:** passed the luck test last season (87.9% vs 84.9%, 2,132 bets, +2.0% at best price). This season it is exactly at expectation (84.3% vs 84.2%) and loses 1.5–3.6%. Not stable.
- **Under 3.5 at 55–70%:** +3.8% last season at best price, −3.7% to −6.7% this season. Not stable.

## Your rules (football, average price, both seasons combined)

| Rule | Bets | Won vs expected | ROI | 3-leg tickets ROI |
|---|---|---|---|---|
| 1H Over 0.5, bookies ≥70% | 2,973 | 76.1% vs 74.7% | **−3.2%** | −7.7% |
| 2H Over 0.5, bookies ≥75% | 3,641 | 82.5% vs 80.0% | **−3.7%** | −11.0% |
| FT Over 1.5, bookies ≥70% | 4,245 | 79.5% vs 78.6% | **−3.6%** | −10.7% |
| Double chance most-likely option ≥75% | 3,009 | 84.2% vs 82.8% | **−2.7%** | −8.4% |
| Under 3.5 ≥70% | 1,803 | 76.3% vs 75.0% | −2.9% | −9.4% |
| Under 4.5 ≥70% | 4,628 | 85.2% vs 82.4% | −1.3% | −3.5% |
| BTTS Yes ≥60% | 964 | 63.4% vs 63.4% | −5.0% | +0.3% |

- These bets **do win more often than the soft bookies' odds suggest**. For example, 2H Over 0.5 wins 82.5% where the average price implies 80%. But the bookmaker's margin is larger than that edge, so they still lose about 3–4% per bet.
- **Accumulators make it worse:** a 3-leg ticket stacks three margins, which turns −3% into −8% to −11%.
- **Leagues:** 1H Over 0.5 does best in Scotland (+4.3%), the Eredivisie (+2.0%) and LaLiga (+0.7%), and worst in the Premier League (−8.0%), Champions League (−8.0%) and Liga Portugal (−8.4%). 2H Over 0.5 only breaks even in Turkey (+0.2%).

## Basketball (this season only, 1,200 games)
- **1H Over at the main line loses clearly:** 47.1% won vs 50.0% expected, ROI **−12.1%**, both halves of the sample. Taking it at the opening price doesn't help (−11.4%), and nor does following line moves toward the Over (−6.1%). Full-game Over: −11.4%.
- **Unders do better:** 1H Under won 52.9% vs 50% (−1.2% ROI) and full-game Under 52.6% vs 50%. Still not profitable at average odds.
- Moneyline favourites at 60–80% lose 8.2%. Home underdogs at 30–45% sit around break-even (+1.6%, only 177 bets).
- This is one season and about 7 weeks of data. Stage 3 adds 4 seasons.

## What this means for betting now
1. Stop betting 1H/2H Over 0.5, Over 1.5 and DC-favourite rules as accumulators. Over thousands of games they lose about 3–4% per single and 8–11% per 3-leg ticket.
2. Basketball 1H Overs, as a blanket rule, lose about 12%. Avoid them unless a model filter is proven separately.
3. The only possible edge so far is **taking the best price across bookmakers** on high-probability double chances or favourites. Even that is about +1% to +3% and not yet proven.

Next report: `stage2_with_second_tier.txt` (adds 18 second-tier football leagues), then `stage3_four_seasons.txt`.
