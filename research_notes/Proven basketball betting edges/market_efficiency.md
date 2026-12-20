# Efficiency of basketball betting markets, by league and bet type

Scope note: compiled 2026-12-20 from about 17 searches and fetches. Several key PDFs (European ten-league study, UNR thesis, Baryla et al. on SSRN) returned 403 errors, so for those only search-result abstracts and snippets were available. Each such case is flagged. Nothing below is filled in from memory. Where a classic paper could not be opened, it appears in Gaps.

## 1. How efficient are NBA point spread, totals and moneyline markets?

### Takeaway
Across about 30 years of data, the main NBA game markets (spread, total, moneyline) are close to efficient at closing prices. Simple rules lose roughly the bookmaker's margin. The few anomalies were small (big home underdogs, early-season totals, the 2020 no-crowd "bubble"), mostly faded in later samples, and none points toward short-priced favourites. "Profitable" model results in the literature mostly use in-sample tuning plus line-shopping across many books.

### Cited Findings
- **Compton & Sigler, "NBA Gambling Inefficiencies: A Second Look" (The Sport Journal, c. 2012).** 10,325 NBA games, 2000-01 to 2007-08 (Gold Sheet closing lines), Even–Noble log-likelihood tests, break-even 52.38% at -110. Results: overs won 49.87% overall and underdogs ATS won 49.86%, so neither side rejects a fair bet. Underdogs of +10 or more: 52.08% (689 games), not significant. Home underdogs of +10 or more: 59.52% on a tiny sample, profitable only in 2000-04 (69.44%) and not significant in 2004-08. The authors conclude both markets are efficient and "the inefficiency fades in the most recent sample period." The paper also has internal table inconsistencies (175 vs 141 ties). — [Sport Journal](https://thesportjournal.org/article/nba-gambling-inefficiencies-a-second-look/)
- **Prior work as summarised by Compton & Sigler (original papers not opened):**
  - Paul & Weinbach (2005), NBA spreads 1995-96 to 2001-02: favourites over-bet; betting big underdogs rejected a fair bet; big home underdogs were profitable.
  - Paul, Weinbach & Wilson (2004), NBA totals 1995-2002: overs over-bet in high-total games; eight total bands above 52.38%, five rejecting a fair bet, none rejecting the no-profit hypothesis.
  - Paul & Weinbach (2008), using actual dollars wagered: overs drew more money, but informed bettors pushed totals to where unders were unprofitable.
  - Levitt (2004): bookmakers shade lines to exploit bettor bias.
  - Humphreys (2010): NBA point-spread shading.
  - Gandar et al. (1988, 1998, 2000): the betting public removes opening-line biases by game time.
  — [Sport Journal (literature section)](https://thesportjournal.org/article/nba-gambling-inefficiencies-a-second-look/)
- **Baryla, Borghesi, Dare & Dennis, "Learning, Price Formation and the Early Season Bias in the NBA" (SSRN 2149603).** NBA totals lines are significantly biased early in each season; spread (sides) lines show no similar bias. Betting against the closing total in the early weeks reportedly won 56.72%, and the bias was not fully removed by the market. Full text returned 403, so the sample size and period are not verified here; this summary comes from the search abstract. — [SSRN](https://papers.ssrn.com/sol3/Delivery.cfm/SSRN_ID2149603_code1886702.pdf?abstractid=2149603&mirid=1)
- **Woodward-hosted copy of Paul & Weinbach (International Journal of Sport Finance, 2008)** on bettor behaviour in NBA markets: favourites draw a disproportionate share of spread bets and bettors lean to overs. — [PDF](https://kylewoodward.com/blog-data/pdfs/references/paul+weinbach-international-journal-of-sport-finance-2008A.pdf)
- **A five-season NBA study (title and authors not verified; Academia.edu "Is the NBA betting market efficient?")** confirms weak-form efficiency but rejects semi-strong efficiency. — [Academia.edu](https://www.academia.edu/27860819/Is_the_NBA_betting_market_efficient) (search snippet only)
- **University of Nevada, Reno thesis on post-2018 US legalization (MLB, NBA, NFL, NHL).** The snippet says spread and totals markets became less efficient after legalization and that the "Totals market is efficient for the NFL, but not for the MLB, NBA, or NHL." Full text returned 403, so effect sizes and whether anything was profitable after vig are unverified. — [UNR](https://scholarwolf.unr.edu/server/api/core/bitstreams/92ea25df-3c08-4dab-99e7-b6cc1ad42f16/content)
- **Ramesh, Mostofa, Bornstein & Dobelman, "Beating the House" (arXiv 1910.08858, 2019).** Vegasinsider closing odds across many Las Vegas books.
  - Random benchmarks: random NBA spread bets over 4,019 games returned -4.39% ROI (95% CI -7.27 to -1.43). This is the only interval in the table that excludes 0, i.e. you reliably lose the vig. Random NBA moneyline bets returned +0.54% (CI -3.26 to 4.23). Moneyline bets made 67% of the time on the favourite returned -1.04% (CI -4.47 to 2.39). The authors "cannot reject the null hypothesis that sports betting markets are jointly efficient."
  - Their positive-EV algorithm takes the **maximum moneyline across books** (line-shopping) and tunes epsilon and EV thresholds by maximising total return on the same data. It reports +9.04% (Simple, 1,500 NBA bets) and +11.18% (Weighted, 619 bets). NCAAB: +4.07%, 645 bets. WNBA: +17.01%, 151 bets. There is no separate out-of-sample test, so these are **in-sample** results that depend on getting the best price among many books.
  - Yearly NBA ROI ranged from -3.68% to +36.52%.
  — [arXiv](https://arxiv.org/pdf/1910.08858)
- **Qureshi & Zaman, "The Impact of COVID-19 on Sports Betting Markets" (arXiv 2109.07581, 2021).** 109,249 games (2010-2021), of which 17,196 are NBA (2007-2021), using SportsBookReviewsOnline moneylines.
  - In normal seasons the NBA underdog won about 30% of the time.
  - In the COVID bubble the underdog won about 38%. Flat underdog betting returned 16.7%, concentrated in underdogs at +233 to +400.
  - Per-season Wilcoxon tests found a positive underdog margin **only** in the two COVID seasons (p = 0.001).
  - After fans returned in 2020-21 the margin turned negative again.
  - NFL, NHL, MLB and NCAAF stayed efficient. NCAAB differed only on some tests.
  - This was a one-off structural shock (no crowds), not a lasting edge.
  — [arXiv/ar5iv](https://ar5iv.labs.arxiv.org/html/2109.07581)
- **Karl Whelan (economist, Univ. College Dublin), "The Truth about Closing Line Value" (blog excerpt of his book *Fine Margins*).** NBA moneylines 2022-23 to 2024-25: 3,670 games and about 10 US licensed books per game via The-Odds-API, with quotes from 24 hours to 10 minutes before tip-off.
  - NBA margin is about 4.5%.
  - He calls NBA moneylines "an efficient market, with no favorite-longshot bias."
  - Of the five positive-CLV deciles, three were still unprofitable. Only the top decile made meaningful money (+11.4%).
  - He says college basketball differs: CLV is easily obtained by betting underdogs early.
  — [karlwhelan.com](https://www.karlwhelan.com/?p=2595)
- **Lopez, Matthews & Baumer, "How often does the best team win?" (Annals of Applied Statistics 12(4), 2018, 2483-2516).** Uses 2006-2016 betting-market moneyline probabilities as the measure of true team strength. The paper treats the market as an accurate probability source, and the NBA comes out the least random of the four North American leagues. NBA-specific figures were not retrieved here. — [arXiv 1701.05976](https://arxiv.org/abs/1701.05976v3); [Lopez blog](https://statsbylopez.netlify.com/post/lessons-hidden-in-sports-betting-markets/)
- **A 34-year NBA "hot hand" point-spread study (International Journal of Financial Studies, 2014, doi 10.3390/ijfs2040359)** exists. Its results were not opened. — [MDPI](https://doi.org/10.3390/ijfs2040359)

### Inferences
- The consistent pattern: closing NBA prices are well calibrated, and the only documented biases favour **underdogs and unders**, not favourites. No study found a favourite bias that a bettor can exploit. Short-priced NBA favourites (1.15–1.45) are priced about fairly before margin, so a soft book's extra margin makes them negative-EV. This matches the user's failed out-of-sample backtest of match favourites and totals.
- "Profitable" academic strategies need (a) many books and the best price, (b) in-sample parameter tuning, or (c) a rare shock (COVID). None suits single-book accumulators.

### Gaps
- Brown & Sauer (1993, NBA hot hand / AER), Gandar et al.'s original basketball results, Kain & Logan (2014, "Are sports betting markets prediction markets?", NBA/NFL/NHL/NCAAF) and Levitt-style tests specific to NBA could not be opened here. Searches for Kain & Logan returned only unrelated prediction-market news.
- No 2020–2026 peer-reviewed NBA closing-line efficiency study with sample sizes was found beyond Whelan and Qureshi & Zaman.

## 2. Are NCAA, WNBA, EuroLeague, other European, Australian and Asian leagues less efficient?

### Takeaway
NCAA basketball shows small, specific anomalies (big underdogs of 20 or more, some tournament effects) but overall efficiency is not rejected. A multi-league European study found no inefficiency in the ten most popular European leagues. WNBA has only small-sample evidence. **No studies were found on the NBL, CBA, Japan's B.League, Korea's KBL or the Philippine PBA.**

### Cited Findings
- **Paul & Weinbach (Journal of Economics and Finance 29(3), 2005).** NCAA men's basketball regular season 1996-97 to 2003-04: efficiency cannot be rejected in the full sample. The anomaly: betting **underdogs** when the favourite is laid 20 points or more beat what efficiency implies. — [IDEAS](https://ideas.repec.org/a/spr/jecfin/v29y2005i3p403-408.html)
- **Colquitt, Godwin & Caudill (Journal of Business Finance & Accounting 28(1-2), 2001)** compared the efficiency of the college basketball spread market across games; later reviews describe the inefficiencies found as limited. — [IDEAS](https://ideas.repec.org/a/bla/jbfnac/v28y2001i1-2p231-248.html)
- **Douglas (Journal of Economic Insight 40(2), 2014).** NCAA tournament seeding bias is not fully removed by the betting market. — [IDEAS](https://ideas.repec.org/a/mve/journl/v40y2014i2p1-17.html)
- **Hickman (Journal of Economics and Finance, 2020).** NCAA tournament 1996-2019: ACC teams covered less than efficiency implies, especially in the first round. (Search summary; not opened.) — [verso.uidaho.edu](https://verso.uidaho.edu/esploro/outputs/journalArticle/Efficiency-in-the-madness-examining-the/996651783101851)
- **Ramesh et al. 2019.** Random NCAAB moneyline betting returned -6.44% over 1,140 games, the worst of the five leagues, which suggests a higher effective margin. The tuned in-sample algorithm returned +4.07% (NCAAB) and +17.01% (WNBA, only 151 bets). — [arXiv](https://arxiv.org/pdf/1910.08858)
- **Annals of Operations Research (2022), doi 10.1007/s10479-022-04950-7.** The ten most popular European basketball leagues, data from 2004 onward. Weak-form efficiency and home advantage: **no evidence of market inefficiency** before or after COVID ghost games, and bookmakers price in home advantage. Full text returned 403; authors, match count and odds source are unverified. — [Reading repository](https://centaur.reading.ac.uk/107293/9/s10479-022-04950-7.pdf); [Bologna repository](https://cris.unibo.it/bitstream/11585/894931/4/s10479-022-04950-7.pdf)
- **Vilnius University bachelor thesis.** Tests EuroLeague efficiency by simulating strategies and notes the league had not been studied before. Findings not retrievable. — [VU](https://epublications.vu.lt/object/elaba:193224883/MAIN)
- **Qureshi & Zaman.** NCAAB's COVID-period change was significant only on Mann-Whitney tests, not robustly. — [ar5iv](https://ar5iv.labs.arxiv.org/html/2109.07581)

### Inferences
- The documented NCAA and European anomalies point toward underdogs or specific matchups, not high-probability favourite legs at 1.15–1.45.
- That smaller leagues are "less efficient" is plausible because of lower liquidity, but no published study shows it, and a soft book's margin on those leagues is likely higher, which offsets any gain.

### Gaps
- No studies found for the Australian NBL, Chinese CBA, B.League, KBL, PBA, or lower European divisions.
- No WNBA-specific efficiency paper beyond Ramesh et al.'s 151-bet sample.
- Turkey, Italy, Germany, France, Greece and Spain ACB are possibly inside the ten-league study, but league-by-league results are unverified.

## 3. Quarter/half markets, team totals, player props, live markets

### Takeaway
Peer-reviewed evidence is very thin. No peer-reviewed study of NBA player props or the "unders bias" with stated samples was found. Live-market evidence is tiny-sample: one 2002 study of 18 NBA Finals games found broadly efficient price adjustment, and a 4-game thesis found rigidities. Quarter, half and team-total efficiency is unstudied in what was found.

### Cited Findings
- **Debnath, Pennock, Giles & Lawrence (ACM EC 2003), "Information incorporation in online in-game sports betting markets."** 52 in-game markets, including 18 basketball games from the 2002 NBA Finals. Prices approach the correct outcome over time and move closely with game events, consistent with efficiency. — [PSU PDF](https://clgiles.ist.psu.edu:443/papers/ACM-2003-Sports-Betting.pdf); [PSU record](https://pure.psu.edu/en/publications/information-incorporation-in-online-in-game-sports-betting-market/)
- **André Dias, ISCTE master's thesis (2016).** Near second-by-second NBA live odds in 4 NBA Finals games versus model win probability: in-play markets were not fully efficient, with rigidities stopping instant reaction. The sample is far too small to generalise. — [ISCTE](https://repositorio.iscte-iul.pt/bitstream/10071/13473/1/AndreDias_tese.pdf)
- **Cheng, Yang & Zou (arXiv 2605.00864, 2026).** Polymarket NBA markets: combinatorial (cross-contract) inconsistencies, 290 active episodes, mostly in the final minutes of live play. These are prediction-market arbitrages, not bookmaker prices. — [arXiv](https://arxiv.org/html/2605.00864v1)
- **Player props.** Searches returned only tipster and commercial sites. One claims unders beat overs 60.3% vs 51.6% ([basketballpropbets.com](https://basketballpropbets.com/articles/under-vs-over-props-strategy/)), with no method or sample. Other newsletters report contradictory, small-window results ([dailymlplays](https://dailymlplays.substack.com/p/what-worked-what-didnt-may-24-nba)). **These claims do not meet an evidence standard.**

### Inferences
- The "props unders" idea matches the documented general bettor preference for overs in game totals (Paul & Weinbach 2008), but no rigorous prop-level test was found. It is an untested hypothesis, not a proven edge.

### Gaps
- No academic tests of NBA quarter/half lines, team totals, or rebounds/assists props.
- No large-sample live NBA bookmaker efficiency study.

## 4. Closing vs opening lines (CLV), and Pinnacle/exchange vs soft books

### Takeaway
The literature treats closing prices as the most accurate: early biases get corrected by tip-off (Gandar et al., Baryla et al.'s exception for early-season totals). Whelan shows positive CLV alone does not guarantee profit against a 4.5% NBA margin. No peer-reviewed study comparing Pinnacle NBA prices with soft-book NBA prices was found.

### Cited Findings
- Gandar et al. (1988, 1998, 2000), as summarised by Compton & Sigler: the public removes opening-line biases by game time. — [Sport Journal](https://thesportjournal.org/article/nba-gambling-inefficiencies-a-second-look/)
- Ramesh et al.: the bookmakers' last updates usually came within an hour of the game and were treated as the most accurate. Their edge came from price differences across casinos, i.e. soft books deviating from the consensus. — [arXiv](https://arxiv.org/pdf/1910.08858)
- Whelan:
  - NBA moneyline closing consensus across about 10 US books.
  - Only the top CLV decile (CLV about 5% or more) was clearly profitable (+11.4%).
  - The ninth decile (CLV about 5%) made only +0.2%.
  - College basketball offers easy CLV on early underdogs.
  — [karlwhelan.com](https://www.karlwhelan.com/?p=2595)
- A related thesis on MLB (not basketball): the favourite-longshot bias is present in opening odds and disappears in closing odds (search snippet). — [search result, Harvard DASH](https://dash.harvard.edu/handle/1/42731133)
- Pinnacle-as-benchmark claims (for example "within 0.5–1 point of true probability", NBA spread Brier score about 0.215) appear only on unsourced blogs ([sports-models-kb](https://sports-models-kb.pages.dev/closing-line-value-pinnacle), [sharpery](https://sharpery.vercel.app/education/closing-line-truth)). **They are not verified and should not be relied on.**

### Inferences
- For a SportyBet bettor, the practical test of any basketball leg is whether its price beats the sharp consensus close (for example Pinnacle or the median of many books). Soft books priced off a feed (Sportradar) mostly copy the consensus line and add margin, so edges appear only when they lag the market (stale lines, late injury news), not from statistical rules.

### Gaps
- No academic measurement of Pinnacle or Betfair NBA closing accuracy versus soft books.
- No study of Sportradar-fed African books.

## 5. Soft-book margins on basketball and break-even win rates

### Takeaway
Standard -110/-110 spreads and totals carry about a 4.5% margin, so the break-even rate is 52.38%. Whelan measures about 4.5% on US NBA moneylines. At short accumulator prices, the break-even win rate is simply 1/odds, and each leg's margin compounds across the ticket.

### Cited Findings
- Break-even 52.38% at -110 (decimal 1.909) on spreads and totals. — [Compton & Sigler](https://thesportjournal.org/article/nba-gambling-inefficiencies-a-second-look/)
- Random NBA spread betting loses -4.39% (4,019 games) and random NCAAB moneyline betting -6.44% (1,140 games), the realised cost of the margin. — [Ramesh et al.](https://arxiv.org/pdf/1910.08858)
- NBA moneyline margin is about 4.5% at US licensed books, 2022-2025. — [Whelan](https://www.karlwhelan.com/?p=2595)
- Two prices of 1.90 sum to about 105% implied probability (a 5% overround), an example from a EuroLeague guide. — [Eurohoops](https://www.eurohoops.net/en/bet/2046382/how-to-read-euroleague-odds-a-beginners-guide-to-basketball-betting-markets/)

### Inferences (arithmetic, not sourced studies)
- Break-even single-leg win rates: 1.15 → 86.96%, 1.20 → 83.33%, 1.25 → 80.0%, 1.30 → 76.92%, 1.35 → 74.07%, 1.40 → 71.43%, 1.45 → 68.97%.
- A leg that wins 82% only pays at a price of at least 1.22.
- Because the literature finds NBA favourites fairly priced at sharp closes, a soft book's margin (likely at least 5–8% on minor leagues; SportyBet-specific margins were not found in research) pushes expected win rate below break-even. Over an n-leg accumulator, the loss compounds to roughly (1 − margin)^n.
- No study supports a basketball leg type that clears 78–82% at a positive expected value at these prices.

### Gaps
- No published measurement of SportyBet or Sportradar-fed basketball margins. The user's own `tracking/sportybet_archive/` could measure this directly by comparing implied overround on 1X2/moneyline and totals.
