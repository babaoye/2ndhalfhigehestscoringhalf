# Documented inefficiencies (biases) in basketball betting markets: are they still real?

Scope note: about 22 searches and fetches. Many primary papers are paywalled, so several findings come from abstracts, RePEc/IDEAS pages or other papers' summaries. Those are flagged. Most academic work tests **NBA point spreads at -110 (break-even 52.38%)**. Almost none tests the **1.15–1.45 favourite-price band** the reader needs. No study found here documents any basketball angle that wins 78–82% of the time. Spread and total bets are built to land near 50%. High win rates come only from heavy moneyline favourites, and their win rate is set by the price, not by a bias.

## 1. Favourite-longshot bias (moneylines and spreads; NBA, NCAA)

### Takeaway
In NBA spreads, older data (1995–2002) showed bettors over-backing big favourites, so big underdogs covered more. Later replications (2000–2008) found the edge shrank to "fair" and no longer beat the vig. For heavy moneyline favourites (the reader's price band), there is no rigorous published evidence that they win more often than the price implies. The weak evidence that exists says they are slightly *over*-priced, which is the opposite of what the reader needs.

### Cited Findings
- **Paul & Weinbach (2005), J. Sports Economics 6(4):390–400.** NBA point spreads. Bettors over-bet favourites. Betting big underdogs "rejects the null of a fair bet" (it was profitable in their sample). Search summaries give the data period as about 1995–2002. — [SAGE](https://journals.sagepub.com/doi/10.1177/1527002504266861); [IDEAS](https://ideas.repec.org/a/sae/jospec/v6y2005i4p390-400.html)
- **Replication / market learning: Compton & Sigler, "NBA Gambling Inefficiencies: A Second Look" (Sport Journal, c.2012).** 10,325 NBA games, 2000-01 to 2007-08, Gold Sheet lines, Even–Noble log-likelihood tests:
  - All underdogs ATS: 49.86%.
  - Underdogs of 10+ points: 52.08% (689 games), not significant (51.45% in the earlier half, 52.63% in the later half).
  - Road dogs 10+: 51.57% (639 games), not significant.
  - Home dogs 10+: 59.52%, but only on about 50 games. 69.44% in 2000–04 (significant), 65.79% in 2004–08 (not significant).
  - The authors say the Paul–Weinbach big-dog edge had faded. The paper's tables contain typos and inconsistencies. — [The Sport Journal](https://thesportjournal.org/article/nba-gambling-inefficiencies-a-second-look/)
- **Sportsbook behaviour (Levitt-model test), NBA 2004–2007 sportsbook betting data.** The share of bets on the favourite rises with every extra point of spread. Books shade spreads (set "biased" lines) instead of balancing action. — [Academia.edu: Price Setting in the NBA Gambling Market (2008)](https://www.academia.edu/27336791/Price_Setting_in_the_NBA_Gambling_Market_Tests_of_the_Levitt_Model_of_Sportsbook_Behavior)
- **NCAA basketball, Wolfers (2006).** 44,120 Division I games, 1989–2005. Strong favourites (about 12+ points) covered less often than they failed to cover (about a 6-percentage-point asymmetry). Wolfers read this as possible point shaving.
  - Bernhardt & Heston, Johnson (2009) and Borghesi, Paul & Weinbach (2010) disputed that reading: the outcome distribution around the spread need not be symmetric.
  - Either way, the effect is about heavy NCAA favourites *covering*, not about winning outright. — [Wolfers paper PDF](https://www.stat.berkeley.edu/~aldous/157/Papers/PointShaving.pdf); [Illinois News on the critique](https://news.illinois.edu/view/6367/206875); [JSA case study](https://doi.org/10.3233%2FJSA-150011)
- **NCAA longshots (Finance Research Letters, 2004), "Betting on long shots in NCAA basketball games and implications for skew loving behavior."** Abstract only. Full text was blocked (403), so I could not get the numbers. — [ScienceDirect](https://www.sciencedirect.com/science/article/abs/pii/S1544612304000273)
- **NBA moneylines at Pinnacle.** A blog analysis (Towards Data Science, no sample size or significance tests) binned Pinnacle implied probabilities. It found huge favourites "slightly overrated" and huge underdogs slightly underrated. — [TDS](https://towardsdatascience.com/why-you-are-betting-on-the-wrong-nba-teams-39e2bf98588/)
- **arXiv 2109.07581 (2021, COVID-era moneylines; Illustrator metadata names Tauhid Zaman).** The search abstract reports a moneyline inefficiency in the NBA "not seen for any other sport." It comes mostly from games with underdog odds of +233 to +400 (that is, the *underdog* side). I could not read the full PDF to get returns. — [arXiv](https://arxiv.org/pdf/2109.07581v1.pdf)
- **General mechanism.** In many sports markets, normalised odds-implied probabilities understate favourites and overstate longshots (the classic FLB). But DataGolf argues this is often a modelling artefact rather than a real inefficiency. — [NBER conference paper](https://conference.nber.org/conf_papers/f144718.pdf); [DataGolf](https://datagolf.com/fav-longshot-not-a-bias)

### Inferences
- The only basketball FLB evidence that is significant and beats the vig (big NBA underdogs ATS) is from data before 2003. It fades in later data and sits on the underdog side. It cannot produce 78–82% legs.
- For heavy moneyline favourites, the best guess is "priced about right or slightly over-priced." At a soft book with a higher margin than Pinnacle, the favourite side is likely to have *negative* expected value. That fits the reader's failed backtest of basketball match favourites.

### Gaps
- No peer-reviewed study of NBA or EuroLeague moneyline favourites in the 1.15–1.45 band against outcomes. Any check would need the reader's own closing-odds data.
- No studies found on FLB in European, African or Asian basketball leagues, which is where SportyBet lists many games.

## 2. Home underdogs and home-court advantage mispricing (including the post-COVID decline)

### Takeaway
NBA home advantage has been shrinking since the 1990s, and it collapsed in the empty-arena 2020-21 season. Markets were slow at first: home teams covered only 46.6% in early 2021. Home-underdog edges seen in early-2000s data had faded by 2004–08. Today, home advantage is best treated as priced.

### Cited Findings
- **Home dogs of 10+ points (2000–04): 69.44% ATS on about 25 games (significant). 2004–08: 65.79%, not significant.** The authors call it fading. — [Compton & Sigler](https://thesportjournal.org/article/nba-gambling-inefficiencies-a-second-look/)
- **2020-21 empty-arena season.** Through 20 Jan 2021, home teams were 97-111-1 ATS (46.6%). This is a betting column, not a study. — [Uproxx/Dime](https://uproxx.com/dimemag/nba-betting-trends-2020-21-season-january-fade-home-court/)
- **Pre-COVID decline.** ESPN reported home-court advantage was cut by about 28.5% over two seasons (around 2013–15), the largest two-year drop in NBA history. Home advantage has been falling since the mid-1990s. Proposed causes include more three-point shooting, charter travel, and less referee bias. — [ESPN](https://africa.espn.com/nba/story/_/id/12241619/home-court-advantage-decline); [Inside Science / AIP](https://ww2.aip.org/inside-science/the-subtle-biases-that-influence-home-court-advantage)
- **Denver altitude.** Lopez, Matthews & Baumer (2018), whose estimates come from betting-market data, found Denver had the largest home edge of any team in the four US leagues: about 66–67% win chance at home against an equal opponent, versus about 62% typical. Because the estimate is drawn from market prices, the market already prices the altitude effect. No study of Denver's record *against the spread* was found. — [MSU Denver RED summary](https://red.msudenver.edu/2018/advantage-altitude-exploring-the-largest-home-advantage-in-sports/); [ESPN 2023](https://global.espn.com/nba/story/_/id/37762170/nba-finals-2023-how-denver-altitude-gives-nuggets-edge)

### Inferences
- Shocks to home advantage (like COVID) produced brief mispricing that disappeared within a season. Nothing documented is still exploitable.
- Altitude is real on the court but is already in the prices.

### Gaps
- I did not find a peer-reviewed paper measuring how fast NBA spreads adjusted to the no-fan home advantage. Search terms "empty arena" / "ghost games" betting efficiency are worth a follow-up.

## 3. Rest, back-to-backs, travel, time zones, altitude

### Takeaway
One peer-reviewed study (19 seasons, published 2010) found home teams on the second night of a back-to-back, facing a rested visitor, did poorly ATS, especially after flying east. Practitioner sources say books now price rest explicitly. No later replication confirms the effect still exists.

### Cited Findings
- **Ashman, Bowman & Lambrinos (2010), J. Sports Economics 11(6):602–613, "The Role of Fatigue in NBA Wagering Markets: The Surprising 'Home Disadvantage Situation'."** Over 19 seasons, home teams on the 2nd game of a back-to-back, when the visitor had 1–2 days of rest, performed "poorly against the spread." The effect was larger when the home team had travelled 1–2 time zones east. The exact ATS percentage and game count were not on the abstract page. — [IDEAS](https://ideas.repec.org/a/sae/jospec/v11y2010i6p602-613.html)
- **arXiv 2412.21181 (2024).** Tests whether next-day results depend on the previous day's city. It notes a simple arbitrage like this "has already been considered and factored into bookmakers' expectations." I did not confirm its results. — [arXiv](https://export.arxiv.org/pdf/2412.21181)
- **Bookmaker statement.** A Westgate SuperBook executive said load management and rest are "already being factored in" to lines (practitioner source). — [CBS Sports](https://www.cbssports.com/nba/news/betting-on-basketball-in-nbas-era-of-load-management-how-to-capitalize-on-this-growing-trend)

### Inferences
- The fatigue edge was published in 2010 and is widely known. Market-learning logic, plus a bookmaker's own statement, suggests it is priced today. It was also a spread edge (about 50% base rate), so it cannot create an 80% leg.

### Gaps
- No post-2010 replication of the back-to-back ATS result was found. No study of altitude or time-zone effects on *totals*.

## 4. Streaks, the "hot hand", recency and overreaction

### Takeaway
Spreads do over-adjust to streaks (bettors back hot teams). But by the 2000s, fading streaks no longer beat the vig. Paul & Weinbach (2011) found the closing line was an unbiased forecast even though streak teams drew more bets.

### Cited Findings
- **Camerer (1989)** suggested fading winning streaks could pay, because spreads react to streaks while outcomes do not. **Brown & Sauer (1993)** showed both spreads and outcomes respond to streaks, and any edge was wiped out by transaction costs. — summarised in [Univ. of Alberta WP 2011-16](https://sites.ualberta.ca/~econwps/2011/wp2011-16.pdf) and [Kennesaw WP](https://campus.kennesaw.edu/colleges-departments/coles/research/docs/fall-2017/fall17-02.pdf)
- **Paul & Weinbach (2005)** found betting against winning streaks profitable (1990s–2002 NBA spreads). — [IDEAS](https://ideas.repec.org/a/sae/jospec/v6y2005i4p390-400.html)
- **Paul & Weinbach (2011), J. Gambling Business & Economics 5(2):42–56.** Six seasons of betting-volume data. Teams on streaks attract significantly more bets, but the closing price is an "optimal and unbiased forecast." Fading the hot hand does not win more than efficiency implies. This is *market learning* compared with their own 2005 result. — [IDEAS](https://ideas.repec.org/a/buc/jgbeco/v5y2011i2p42-56.html)
- **Waggoner, Wines, Soebbing, Seifried & Martinez (2014), Int. J. Financial Studies 2(4):359.** 37,162 NBA games, 1979-80 to 2012-13. Spreads adjust significantly for 11 of 12 streak variables. Actual point differences also respond. The paper does *not* test a betting strategy or report win rates, and it finds no trend in market behaviour over time. — [MDPI](https://mdpi.com/2227-7072/2/4/359)
- **NFL parallel (J. Sports Economics 2014).** Bets rise on streaking teams, but betting with or against streaks earns no profit. — [IDEAS](https://ideas.repec.org/a/sae/jospec/v15y2014i6p636-649.html)

### Inferences
- The streak overreaction is real in prices but too small to beat the vig after the early 2000s. It is not a source of high-strike-rate legs.

### Gaps
- No basketball study found on big-win/big-loss overreaction (margin of the previous game) with recent data.

## 5. Early season, end of season (tanking/resting), playoffs

### Takeaway
The best-documented totals bias is early season: totals lines are set too high in week 1, so **unders won about 57–58% in 2000s–2012 samples**. It is small-sample, gone after the first weeks, and has not been replicated recently. The season-wins futures market showed a profitable overreaction to the previous season. No rigorous tanking or playoff betting study was found.

### Cited Findings
- **Baryla, Borghesi, Dare & Dennis (2007), Finance Research Letters.** NBA totals lines are significantly biased early each season. Sides lines are not. A simple strategy against the closing line won **56.72%**, and the bias was not fully removed by the market. (Numbers from search summary; paper paywalled.) — [ETSU record "Learning, Price Formation and the Early Season Bias in the NBA"](https://dc.etsu.edu/etsu-works/17780)
- **Girdner, Davis, Fodor & Kirch (2013), J. Prediction Markets 7(2):1–9, "Early Season NBA Over/Under Bias."** NBA 2009–2012. In week 1, **58.2%** of games went under, against 52.38% needed to profit. The authors call the sample small. After that, the totals market was "generally very efficient." — [IDEAS](https://ideas.repec.org/a/buc/jpredm/v7y2013i2p1-9.html); [UBPLJ](https://ubplj.org/index.php/jpm/article/view/601); [UWF](https://ircommons.uwf.edu/esploro/outputs/journalArticle/Early-season-NBA-overunder-bias/99380090347306600)
- **NBA season-wins totals (Int. J. Sport Finance 10(2):160–174, 2015).** Profitable over and under strategies existed, because bettors over-weight the previous season. — [IDEAS](https://ideas.repec.org/a/jsf/intjsf/v10y2015i2p160-174.html)

### Inferences
- The early-season under edge is a roughly 57% total-line edge on a few dozen games a year. Even if it still existed, it is far below 78–82% and cannot fill tickets.

### Gaps
- No peer-reviewed study found on late-season tanking or resting, or on playoff-specific ATS or totals bias, in basketball.

## 6. Totals (overs vs unders, public over-bias, pace, high-profile games)

### Takeaway
Bettors put more money on overs, but in 2000–2008 NBA data overs won 49.87%. Totals were fair, and no over/under strategy beat the vig. There was no full-season under bias outside the first weeks.

### Cited Findings
- **Compton & Sigler.** Overs won 49.87% across 10,325 games. Totals of 211–220 showed over rates above 52.38% in 8 of 10 cases, but none was significant. — [Sport Journal](https://thesportjournal.org/article/nba-gambling-inefficiencies-a-second-look/)
- **Paul et al. (2004)**, as summarised: high totals were over-bet, but no strategy was profitable after commission. Dollar-volume data show overs get a much larger share of bets, while informed money keeps totals fair. — summarised in [Compton & Sigler](https://thesportjournal.org/article/nba-gambling-inefficiencies-a-second-look/)
- **Paul, Weinbach & Wilson** (cited in Waggoner et al. 2014). Streak-based strategies on NBA totals were unprofitable. — [MDPI](https://mdpi.com/2227-7072/2/4/359)
- **Season-level swings** (anecdotal): unders 148-102-3 (59.2%) part-way through one season. The oddsmaker said it would correct as lines adjusted. — [Las Vegas Review-Journal](https://www.reviewjournal.com/?p=2484267)

### Inferences
- Any full-game total sits near 50% by construction. The reader's failed totals backtest matches the literature.

### Gaps
- No academic study found on high-profile or national-TV game totals in basketball.

## 7. Referee assignment effects on totals and fouls

### Takeaway
No peer-reviewed study shows NBA referee crews create an exploitable totals edge. The only evidence is practitioner material with small samples.

### Cited Findings
- **DocSports (2010).** Referees who call more fouls see more points, and the over did better in their games. Small samples, no significance tests. — [DocSports](https://www.docsports.com/2010/handicapping-nba-referees-471.html)
- **BettingPros.** Referees affect totals "a little," mostly through foul rates. It tracks each crew against the closing total since 2022-23 (no tests). — [BettingPros referee report](https://www.bettingpros.com/nba/referee-report/)
- The NBA collects detailed referee data internally. — [FiveThirtyEight](https://fivethirtyeight.com/features/how-the-nba-uses-its-data-on-referees)

### Gaps
- No academic test found. Crew assignments are published only on game morning, and SportyBet's basketball coverage is mostly outside the NBA, where referee data is scarce.

## 8. Injury and lineup news timing (late scratches, load management)

### Takeaway
I found no academic study measuring whether basketball lines fully adjust to late injury or rest news. Bookmakers and practitioners say stars move lines by several points within minutes.

### Cited Findings
- Resting two stars on a back-to-back can move a team from 6-point favourite to 3-point underdog "in minutes" (practitioner guide). — [Fox Sports](https://www.foxsports.com/stories/betting/how-to-bet-on-basketball)
- Books say load management is already in the lines. — [CBS Sports](https://www.cbssports.com/nba/news/betting-on-basketball-in-nbas-era-of-load-management-how-to-capitalize-on-this-growing-trend)
- The only academic item found (CMU capstone 2025) studies player performance, not prices. — [CMU](https://www.stat.cmu.edu/capstoneresearch/460files_s25/team15.pdf)

### Inferences
- The only plausible edge here is speed: getting a stale price at a soft book before it updates after news. That is a latency or arbitrage play, not a documented bias. It also conflicts with the reader's rule that every price is rechecked just before booking.

### Gaps
- No peer-reviewed evidence either way.

## 9. Quarter/half and live markets

### Takeaway
There is very little rigorous work. One working paper (UNC Charlotte wp2016-012) uses second-half spreads to test how the market updates after first-half scoring, but the PDF could not be retrieved (TLS error). A thesis on 4 NBA Finals games found some lag in live prices. No result usable as a high-win-rate leg.

### Cited Findings
- UNC Charlotte economics WP 2016-012 studies second-half spreads and totals as the market's halftime update. I could not read the conclusions. — [Charlotte WP](https://belkcollegeofbusiness.charlotte.edu/economic-working-papers/wp-content/uploads/sites/850/2012/10/wp2016-012.pdf)
- ISCTE master's thesis (2016). In-play home-win probabilities sampled second by second in 4 NBA Finals games. It suggests "market rigidities" slow price reactions. Tiny sample. — [ISCTE thesis](https://repositorio.iscte-iul.pt/bitstream/10071/13473/1/AndreDias_tese.pdf)
- Debnath & Giles (2003) reviewed 52 online in-game markets including the NBA. They note earlier work found NBA spread markets broadly consistent with strong-form efficiency. — [PSU PDF](https://clgiles.ist.psu.edu:443/papers/ACM-2003-Sports-Betting.pdf)
- Action Network claims the second-half total over-adjusts after a very low-scoring first half (second-half under profitable). Anecdotal, ROI only. — [Action Network](https://www.actionnetwork.com/nba/second-half-nba-betting-total-over-under-system-trend-2019)

### Gaps
- No academic study found on end-of-game intentional fouling and totals, or on comeback mispricing in live basketball moneylines. Recommended follow-up: Google Scholar "in-play NBA betting efficiency", "halftime line NBA".

## 10. Player props

### Takeaway
I found no peer-reviewed study of NBA player-prop bias. The "unders win more" claim rests on NFL season-long props (about 61%, one bettor's data) and on anecdotes.

### Cited Findings
- 4for4: NFL season-long player-prop unders won about 61% of closing lines in 2021–2022. Single-source data, and the author warns against blind betting. — [4for4](https://www.4for4.com/2023/preseason/key-winning-season-long-player-props)
- A TSN item links Golden State player-point unders to a league-wide scoring drop after a rule change. Anecdotal. — [TSN](https://www.tsn.ca/setting-the-pick-three-trends-towards-the-under-to-consider-1.1751362)

### Gaps
- No academic NBA prop dataset found. The reader would need to collect SportyBet prop lines (the sporty_archive) and results to test this.

## Overall verdict for the reader
- **Every documented basketball inefficiency is a spread or total effect worth roughly 52–58% against a 52.38% break-even.** Most were documented on pre-2010 data and later found to fade: Paul–Weinbach big dogs and streaks, home dogs, and early-season unders after week 1.
- **None comes close to a 78–82% leg at 1.15–1.45.** The only bets that win that often are heavy moneyline favourites or very wide alternative lines, and the evidence (thin as it is) says these are priced fairly or slightly *over*-priced. That matches the reader's failed out-of-sample basketball favourites and totals backtests.
- **Still plausibly live, unreplicated:** early-season totals unders (weeks 1–2) and back-to-back home-team fatigue. Both would need the reader's own large out-of-sample test, and neither fits the Tier 1/2 strike-rate thresholds.
