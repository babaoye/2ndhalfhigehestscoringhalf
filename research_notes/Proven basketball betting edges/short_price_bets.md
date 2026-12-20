# Short-price basketball bets and soft-bookmaker pricing: can a bettor find basketball legs that win at least 80% of the time and are also mispriced?

Researcher's note on scope: I used about 20 tool calls. Peer-reviewed evidence specific to basketball short prices is thin. Where I found only blogs or vendor pages, I say so. I left out every claim I could not tie to a source.

## 1. Heavy-favourite moneylines in basketball: actual win rate against implied probability, and any favourite-longshot or reverse bias

### Takeaway
No study I found shows that NBA or NCAA heavy favourites are reliably underpriced by enough to beat the bookmaker's margin.
- **College basketball:** the best peer-reviewed result is that heavy favourites roughly **break even** (return close to zero). That is better than the average bet, but it is still not a profit.
- **NBA:** the one documented big inefficiency ran the other way. In the COVID no-crowd period, **underdogs** at +233 to +400 were underpriced. That was a temporary, period-specific effect.

### Cited findings
- **Berkowitz, Depken and Gandar (2017)**, *Quarterly Review of Economics and Finance* 63:233–239.
  - College basketball and college football moneyline markets show a standard favourite-longshot bias. This is the first clear evidence of it in US fixed-odds moneyline markets, in contrast to the *reverse* bias found in MLB and NHL.
  - "Betting on heavy favorites yields an average return close to zero" in both sports. The authors say this offsets the negative expected return from the commission.
  - The authors conclude that the markets are "efficient within transaction costs."
  - The abstract page does not state the sample size.
  - [IDEAS/RePEc](https://ideas.repec.org/a/eee/quaeco/v63y2017icp233-239.html)
- **Paul and Weinbach (2005)**, *Journal of Economics and Finance* 29(3):403–408. NCAA basketball point-spread lines, 1996–97 to 2003–04.
  - Overall market efficiency "cannot be rejected."
  - In games with big favourites (20+ points), betting the underdog rejects the fair-bet null.
  - At home, big favourites won more often than efficiency implies, the opposite of the pattern in other sports.
  - This is a **spread** market, not a moneyline market.
  - [IDEAS/RePEc](https://ideas.repec.org/a/spr/jecfin/v29y2005i3p403-408.html)
- **Qureshi and Zaman (2021)**, arXiv:2109.07581, "The Impact of COVID-19 on Sports Betting Markets."
  - NBA moneyline markets became "highly inefficient" during the pandemic.
  - Betting every NBA underdog in that period returned a **16.7%** profit.
  - Most of the inefficiency came from a small share of games with underdog odds of **+233 to +400**, meaning favourites were *overpriced*.
  - The authors found no comparable inefficiency in other sports, and they blame the absence of crowds.
  - The abstract does not state the sample size.
  - [arXiv](https://arxiv.org/abs/2109.07581)
- **Moskowitz (2021)**, "Asset Pricing and Sports Betting," *Journal of Finance* 76(6):3153–3209. About 100,000–120,000 betting contracts across the NBA, NFL, MLB and NHL; sources give the period as two to three decades.
  - The data show momentum and weaker value effects.
  - The returns are "a fraction" of those in financial markets and **do not cover transaction costs**.
  - [EconPapers](https://econpapers.repec.org/RePEc:bla:jfinan:v:76:y:2021:i:6:p:3153-3209); [Yale Insights summary](https://insights.som.yale.edu/insights/what-sports-betting-teaches-us-about-financial-markets)
- **General literature review:** a sports-analytics survey says many researchers have shown that normalised (margin-removed) implied probabilities are accurate, unbiased estimates of win probabilities. [arXiv 2301.04001](https://arxiv.org/pdf/2301.04001)
- **Mechanism (DataGolf, using Buchdahl's method):** the favourite-longshot bias amounts to bookmakers loading proportionally more margin onto longshots than onto favourites. So a favourite's price carries less of the margin, but it still carries some. [DataGolf](https://datagolf.com/fav-longshot-not-a-bias)
- **Unverified blog claims (do not rely on them):**
  - NBA favourites at 1.20 or shorter win "about 80–85%."
  - Favourites at -300 win "about 72–73%."
  - Neither claim cites a dataset. [nbastatsforbetting](https://nbastatsforbetting.com/articles/moneyline-favourites/)

### Inferences
- The best peer-reviewed basketball result for heavy favourites is a return near zero. That is the ceiling for a "blind" approach, before any extra margin a soft book adds over the US books studied.
- A soft book with a higher margin pushes the same strategy below zero.
- This fits the user's own OddsPortal result: match favourites failed out of sample.
- A reverse favourite-longshot bias, where favourites are underpriced, has been documented in **MLB and NHL**, not basketball (as stated by Berkowitz et al.). It would be a mistake to carry the hockey result over to basketball.

### Gaps
- I found no paper with a table of NBA or EuroLeague moneyline win rates by price band (for example 75–80%, 80–85%, 85–90%, 90%+) with sample sizes.
- The user could build that table themselves from free sportsbookreviewsonline-type NBA archives: remove the margin, bin by implied probability, and compare with actual win rates.
- I could not read the full text of Paul and Weinbach (2005), "Bettor Misperceptions in the NBA," *Journal of Sports Economics*.

## 2. Alternate spreads and totals: how books price the tails

### Takeaway
At US books, alternate spreads and totals carry a **higher margin** than the main line.
- **NBA:** 5.1–5.3% on alternates against 4.5% on the main line.
- **College basketball:** spreads rise to 6.5%.

NBA margins are usually modelled as roughly normal around the spread, with a standard deviation of about 12 points. No basketball study shows that tails are systematically mispriced in the bettor's favour.

### Cited findings
- **OddsShopper analysis.** Data: 2.4 million prices from 3,221 games, 25 Oct–14 Dec 2026, across 9 US books (DraftKings, FanDuel, BetMGM, Caesars, Fanatics, BetRivers, bet365, Hard Rock, theScore). Hold = 1 − 1/(sum of implied probabilities), median of last pre-game prices.
  - NBA main lines: spread 4.5%, total 4.5%, moneyline 4.2%.
  - NBA alternates: spread **5.3%**, total **5.1%**.
  - College basketball spread: 4.5% on the main line, **6.5%** on alternates.
  - "Spreads and totals cost more on alternates in every league."
  - [OddsShopper](https://www.oddsshopper.com/research/sportsbook-hold)
- **Margin distribution:**
  - NFL margin minus spread is roughly normal with a standard deviation of about 13.5–13.9 (Stern; replicated on 1978–2012 data).
  - Polson and Stern (2015) model NBA margins as Brownian motion / normal around the spread.
  - An informal NBA estimate puts the standard deviation near 12 points, derived from shooting variance. It is a heuristic, not a fitted study.
  - Sources: [CMU capstone poster](https://www.stat.cmu.edu/capstoneresearch/spring2020/495-Peterson-Poster.pdf); [blog estimate](https://www.goodreads.com/author_blog_posts/16483561-why-is-standard-deviation-of-nba-scores-about-point-spread-12-points); [arXiv 2212.08116 (college football)](https://arxiv.org/pdf/2212.08116)
- **Key numbers:** practitioner write-ups say NBA margins are spread much more evenly than NFL margins, so buying across one number is rarely worth the price. [Deuces Cracked guide](https://www.deucescracked.com/blog/alternate-lines-betting-guide-buying-selling-points); [alt-line pricing write-up](https://walrusquant.github.io/rust-bet-tracker/blog/alternate-line-pricing). These are practitioner sources, not peer-reviewed.
- **Early-season totals bias:** Baryla et al. (2007) find NBA totals lines are significantly biased early each season, but sides lines are not. This was reported in search results; I did not read the full paper. [ETSU record](https://dc.etsu.edu/etsu-works/17780)

### Inferences
- A "safe" alternate line, such as a big favourite at −5.5 instead of −12.5, or a total well below the main line, is priced off the same distribution with extra margin added.
- So it has a high hit rate but no built-in edge.
- Because the normal model is only an approximation, books may misprice the extremes. Whether that error helps or hurts the bettor is not documented for basketball.
- Overtime adds points to totals and changes the margin distribution near zero. That affects overs and unders and close spreads, but I found no basketball study that measures it.

### Gaps
- No study of fat tails or overtime effects in the NBA margin or total distribution.
- No study of hit rate against implied probability for alternate basketball lines.
- No data on alternate-line margins at Sportradar-fed books.

## 3. Team totals, quarter totals and low player-prop lines

### Takeaway
NBA player props carry about **6.3–7.0%** margin against about 4.5–4.8% on spreads, roughly 40% more. NBA alternate points props (5.4%) were cheaper than main points props (6.3%) in one large US dataset. I found no study of hit rate against implied probability for low prop lines, team totals or quarter totals.

### Cited findings
- **Vigged.com.** Data: 96,042 NBA player-prop closing prices from 1,320 games, about one season, US and offshore books. A close counted only if updated within 12 hours of tip-off.
  - Margins: points **6.7%**, points + rebounds + assists 6.8%, rebounds, assists and threes **7.0%** each.
  - By book, margins ranged from 6.0% to 7.7%.
  - A −110/−110 spread is 4.76%, so props cost about 40% more.
  - About 1 in 60 book prices beat the other books' no-vig price by 2 percentage points or more.
  - [Vigged](https://vigged.com/learn/player-prop-vig)
- **OddsShopper (same 2.4M-price dataset as above):**
  - NBA main-line props: points 6.3%, rebounds 6.4%, assists 6.4%, threes 6.4%.
  - NBA alternate points props: **5.4%**.
  - College basketball props: points 5.7%, rebounds 5.8%, assists 5.5%.
  - Taking the best price across 9 books lowers NBA rebounds props to 3.1% and moneylines to 2.4%.
  - Team totals were **not** reported.
  - [OddsShopper](https://www.oddsshopper.com/research/sportsbook-hold)
- **Sportradar sells player and micro markets** ("player-based and casino-style markets," micro markets settling in under 5 minutes). So the prop prices at feed-based books are model prices from the vendor. [Sportradar odds page](https://sportradar.com/betting-gaming/betting/odds/?lang=en-us)
- **No peer-reviewed NBA study:** a search for peer-reviewed NBA prop-efficiency studies found none. The only "blind under" evidence is for **NFL season-long** props (a 60–63% under hit rate), from one author's small sample. [4for4](https://www.4for4.com/2023/preseason/key-winning-season-long-player-props)

### Inferences
- Low prop lines, such as a star scoring 10+ points or getting 3+ rebounds, have high hit rates.
- But they are usually offered only as alternate or milestone lines, or at very short prices.
- The best evidence says they carry a margin at least as large as the spread margin.
- A free backtest is only possible if the user archives SportyBet's own prop prices and joins them to box scores. The project's Sportradar results saver may not include player box scores.

### Gaps
- No public study of hit rates for NBA milestone or alternate props (for example "10+ points") against implied probability.
- No study of quarter-total or team-total margins.
- No data on prop margins at African soft books.

## 4. Soft (feed-priced) books against sharp books

### Takeaway
The strongest evidence on soft books comes from football: Kaunitz, Zhong and Kreiner, with 479,440 games. Averaged odds across books are extremely well calibrated. Soft-book prices that sit above the consensus fair price can be bet profitably, but:
- the value bets they found had a mean price of about **2.32**, not short prices;
- the backtest return was only 3.5%;
- the books **limited the authors' accounts within months**.

Sportradar sells model-based odds suggestions to hundreds of bookmakers. That makes SportyBet-type prices largely the vendor's consensus model plus the operator's margin. I found no basketball-specific study of soft against sharp books.

### Cited findings
- **Kaunitz, Zhong and Kreiner (2017)**, arXiv:1710.02824. Football; 479,440 games from 818 leagues, 2005–2015, 32 bookmakers. I extracted these details from the paper's PDF text.
  - **Calibration:** the consensus probability is 1 / mean odds across books, minus a small fixed margin correction (alpha). Against actual results it gives R² = 0.999. Regression slopes and intercepts were 1.003 / −0.034 (home), 1.081 / −0.057 (draw), 1.012 / −0.037 (away).
  - **Strategy:** bet when one book's odds exceed the consensus-implied fair odds by more than 5% (alpha = 0.05).
  - **10-year backtest on closing odds:** 44.4% hit rate, **+3.5% return**. Random betting gave a 38.9% hit rate and −3.32% return; the strategy was 10.82 standard deviations above random.
  - **Simulation on intraday odds:** selected mean odds **2.32** (SD 0.99), 6,994 bets, $34,932 profit at $50 stakes.
  - **Paper trading (3 months):** 44.4% hit rate, +5.5% return, $1,128.50 profit.
  - **Real money (5 months):** 265 bets, 47% hit rate, $957.50 profit, **+8.5%**.
  - **Paper and real combined:** 672 bets, +6.2%.
  - The expected hit rate from consensus odds closely matched the realised hit rate in every strategy, so the probabilities were well calibrated.
  - "A few months after we began to place bets with actual money bookmakers started to severely limit our accounts." Stakes were cut below $50, and bets needed "manual inspection" or were refused.
  - [arXiv abstract](https://arxiv.org/abs/1710.02824); [code repository](https://github.com/Lisandro79/BeatTheBookie); [MIT Technology Review coverage](https://www.technologyreview.com/2017/10/19/67760/the-secret-betting-strategy-that-beats-online-bookmakers/)
- **Betradar (Sportradar)** sells odds "as odds suggestions to bookmakers" for matches they cannot price themselves.
  - Odds come from sports data fed into mathematical models, recalculated live during games.
  - Coverage is thousands of games across 40 sports.
  - About 450 bookmaker partners as of 2015 (bet365, William Hill, Paddy Power, Ladbrokes, and state lotteries).
  - [Wikipedia: Betradar](https://en.wikipedia.org/wiki/Betradar)
- **Sportradar's own page:** Live Odds are automated, model-based and "overseen by our traders in real time." It also sells player and micro markets. The page does not say whether operators set their own margins. [Sportradar](https://sportradar.com/betting-gaming/betting/odds/?lang=en-us)
- **Scale of managed trading (third-party review, unverified):** Sportradar's Managed Trading Services handled more than 3.5 billion tickets for more than 200 operators in the year to July 2024. [Partnerkin review](https://partnerkin.com/en/b2b/review/sportradar/)
- **NBA official data:** operators must get official NBA data through Sportradar or Genius Sports. [Yahoo/NBA](https://news.yahoo.com/nba-extends-betting-data-deals-120046913.html); [NBA PR](https://pr.nba.com/nba-sportradar-genius-sports-group-partnerships)
- **Sharp-book accuracy:**
  - DataGolf (golf, about 6 years old): Pinnacle closing lines are the most accurate in its database, and other books' closes add little predictive value. [DataGolf](https://datagolf.com/how-sharp-are-bookmakers)
  - An NHL thesis (Aalto) found a significant favourite-longshot bias even in Pinnacle's closing NHL prices. [Aalto thesis](https://aaltodoc.aalto.fi/bitstreams/670d744b-68ff-4443-91d6-392f7c3aa321/download)
  - A football write-up found that timing matters more than the bookmaker: Pinnacle's own price movement to the close is about four times the Pinnacle–bet365 gap. [kvakuz](https://kvakuz.github.io/football-odds-efficiency/)

### Inferences
- The method transfers to basketball. Use free multi-book closing odds (OddsPortal, which the project already has) as the "true" probability. Then flag SportyBet prices that sit above the fair consensus by a threshold.
- That is a value test, not a hit-rate test. In football, value bets clustered around a price of 2.3. For short-priced legs, a 5% price edge is rarely available, because the margin and consensus fair price leave little room. The paper does not measure this directly.
- If SportyBet's basketball prices are a Sportradar feed with margin added, they will track the market consensus closely. Edges would then come mainly from **stale prices**, meaning the feed or operator lagging news such as injuries and rest days, rather than from systematic mispricing.
- Soft books limit winning accounts. This is documented for European books; I have no data on SportyBet.

### Gaps
- No published comparison of SportyBet or other African books' basketball prices against Pinnacle.
- No study of line staleness at Sportradar-fed books.
- Whether SportyBet adjusts Sportradar's prices or margins is unknown. The project's own SportyBet price archive, joined to OddsPortal closing odds, could measure this directly.

## 5. Accumulator math, and break-even win rates at prices 1.15–1.45

### Takeaway
The break-even win rate for a leg is simply 1 / decimal price, because the margin is already in the price. Margins compound across legs, and US regulators' filings show that parlays hold about 15–21% for the book, against about 5% on single bets. A Tier 1 leg that "wins 82%" at a price of 1.20 still loses money: break-even is 83.3%.

### Break-even table
I worked these out myself; they are arithmetic, not taken from a source.

| Decimal price | Break-even win rate (1/price) | True probability if the book's 5% overround is spread evenly (1/(price × 1.05)) | Fair price on that assumption |
|---|---|---|---|
| 1.15 | 86.96% | 82.8% | 1.21 |
| 1.20 | 83.33% | 79.4% | 1.26 |
| 1.25 | 80.00% | 76.2% | 1.31 |
| 1.30 | 76.92% | 73.3% | 1.37 |
| 1.35 | 74.07% | 70.5% | 1.42 |
| 1.40 | 71.43% | 68.0% | 1.47 |
| 1.45 | 68.97% | 65.7% | 1.52 |

Note: the favourite-longshot bias literature (DataGolf; Berkowitz et al.) says favourites carry *less* than their proportional share of the margin. So the true probability of a favourite is somewhat higher than column 3, but still below column 2 unless the market misprices it.

**Accumulator expected value:** with n independent legs, each with true win rate q and price p, the return per unit staked is (q·p)^n − 1. Some of my own arithmetic examples:
- **10 legs at 1.25, q = 0.80:** expected value 0, at exactly break-even. The ticket wins 10.7% of the time.
- **10 legs at 1.25, q = 0.78:** (0.975)^10 − 1 = **−22%**.
- **10 legs at 1.20, q = 0.82:** (0.984)^10 − 1 = **−15%**.
- **10 legs at 1.20, q = 0.85:** (1.02)^10 − 1 = **+22%**.

A 1–2 point error in each leg's estimated win rate swings a 10-leg accumulator by ±15–25%.

### Cited findings
- **Compounding hold:** hold applies to each leg, so it compounds. Three 4.5% legs give about a 13% hold, and five give about 21%. [OddsShopper](https://www.oddsshopper.com/research/sportsbook-hold)
- **Nevada:** parlay win rate for operators was **30.97% since 1984**, against 5.6% on other sports bets. This is a UNLV Center for Gaming Research figure as reported by Covers; I could not access the original study. [Covers](https://www.covers.com/industry/sportsbooks-increased-figures-same-game-parlays-october-26-2022)
- **Illinois, February 2024:** parlay gross margin 18.3%, against an overall sportsbook win rate of 7.8%. [Covers](https://www.covers.com/industry/sports-betting-parlay-mix-increase-profitability-growth-april-2024)
- **New Jersey and Maryland filings:** parlay hold of about 19–21%. [Gambling Insider](https://www.gamblinginsider.com/?p=180114)
- **Deutsche Bank analyst (Santarelli):** single-event holds of 4–6%, against parlay holds "well into double digits." [Covers](https://www.covers.com/industry/sports-betting-parlay-mix-increase-profitability-growth-april-2024)
- **US industry overall, 2025:** $166.94B wagered, $16.96B kept by sportsbooks, a 10.2% hold (American Gaming Association figure, cited by OddsShopper). [OddsShopper](https://www.oddsshopper.com/research/sportsbook-hold)
- **Kelly-type random benchmark:** in arXiv 1910.08858, NBA moneyline ROI confidence intervals for strategies span zero. Reported in search results; I did not read the full paper. [arXiv 1910.08858](https://arxiv.org/pdf/1910.08858)

### Inferences
- For the user's rules, a backtested hit rate of **82% is only profitable at prices of about 1.22 or higher** (1/0.82 = 1.2195). At 1.15–1.20, a leg needs 83.3–87% just to break even.
- The project's tier thresholds (Tier 1 ≥ 82%, Tier 2 ≥ 78%) are therefore not value thresholds on their own. Each leg should also pass a check that its backtested win rate × SportyBet price > 1, ideally with a buffer for estimation error.
- Correlated legs in the same game, such as a favourite plus the under, change the joint probability. Books price same-game combinations at higher holds, and SportyBet may block or reprice correlated combinations. I found no data on SportyBet's handling.
- Overall, the evidence shows that high-probability basketball legs exist at sharp-like prices. It does **not** show that they are mispriced in the bettor's favour.
- The documented route to an edge is the price-comparison (consensus) method, which is value-driven, not hit-rate-driven, and gets accounts limited. It is not "find selections that win at least 80% of the time."

### Gaps
- No peer-reviewed study of the long-run profitability of short-price accumulators specifically; the parlay evidence is operator hold figures.
- No SportyBet-specific data on accumulator boosts, which could change the math if they exist and are large enough. I did not research this.
