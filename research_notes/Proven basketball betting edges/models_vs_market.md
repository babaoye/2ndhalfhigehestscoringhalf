# Basketball prediction models vs the betting market (closing lines): what the evidence shows

Scope: which modelling approaches for basketball (winner, margin, totals, player stats) have been shown to match or beat bookmaker and closing lines, with sample sizes and whether the results are out of sample. Research done 2026-12-20. The search budget was about 25 tool calls. FiveThirtyEight pages now redirect to abcnews.com and web.archive.org could not be fetched, so FiveThirtyEight's own self-evaluation could not be read directly. See the Gaps sections.

## 1. Rating systems (Elo / FiveThirtyEight, KenPom, Sagarin, SRS-type models) vs closing spreads

### Takeaway
Every rigorous comparison found says the same thing: team-rating models are slightly *less* accurate than Vegas spreads. Blending model and market gives at most tiny gains. No peer-reviewed study shows a rating system beating NBA closing lines out of sample. The small ATS "edges" for KenPom or Elo come from single-season blog tallies.

### Cited Findings
- **Manner (2016, Journal of Quantitative Analysis in Sports 12(1):31–41).** Eight NBA seasons, 2006-07 to 2013-14. Models trained on the first half of each season (~615 games) and re-estimated on an expanding window. Forecasts covered the second half of each season plus the playoffs, so this is genuinely out of sample. The benchmark was the Las Vegas **opening** spread. Results: "the betting odds provide the best predictions in terms of MSE and MAE". "The pure model based forecasts perform significantly worse than the betting odds." An equal-weight model+spread combination gave only "very slight improvements". "Overall, about 69% of the game outcomes can be predicted correctly and it seems questionable that much better forecasts are possible." The text extracted from Table 3 is partly garbled but reads approximately: regular-season MSE ≈142–143 for the models vs ≈137.5 for the spread, and correct-winner rate ≈68.1–68.4% for the models vs ≈69.2% for the spread. The in-sample residual variance was ≈130, i.e. "very little room for improvement". — [Manner working paper PDF](https://static.uni-graz.at/fileadmin/_Persoenliche_Webseite/manner_hans/Publikationen/NBA_revision2.pdf); [RePEc record](https://econpapers.repec.org/RePEc:bpj:jqsprt:v:12:y:2016:i:1:p:31-41:n:4)
- Manner's literature review: "A common finding of many studies is that predictions based on betting markets are difficult to beat, thus implying efficiency of the betting markets" (citing Stekler et al. 2010). — [Manner 2016 PDF](https://static.uni-graz.at/fileadmin/_Persoenliche_Webseite/manner_hans/Publikationen/NBA_revision2.pdf)
- **KenPom (NCAA).** Ken Pomeroy's own blog says the market "knows as much as can be known". It gives the college basketball betting line a final-margin RMSE of about 11.3 points and says a line with perfect knowledge would be "probably not much less". (This is a search-snippet summary of the KenPom blog; the page was not fetched in full.) — [kenpom.com blog](https://kenpom.com/blog/wp-json/wp/v2/posts/1865)
- **KenPom vs Torvik vs Vegas, 2024-25 Big Ten, 180 games (blog, single season).** KenPom went 98-82 ATS (54.4%) and Torvik 91-89 (50.6%). "The Vegas line outperforms both Kenpom and Torvik, but only slightly." The sample is far too small to show an edge (the 52.4% break-even is within noise). — [Dr Green and White blog, May 2025](https://drgreenandwhite.blogspot.com/2025/05/kenpom-versus-torvik.html)
- **Lopez & Matthews (2015, JQAS 11(1)).** Won the 2014 Kaggle NCAA tournament contest (~400 entries, log loss). Their model was a weighted blend of logistic regressions on **Vegas point spreads** and KenPom efficiency ratings. They estimated that even under the most optimistic assumptions the entry had only about a 12% chance of winning, i.e. luck was large. Lopez: "Using the right data was much more important… than using more sophisticated models." This shows the market spread is the core input of the best public NCAA probability model. — [arXiv 1412.0248](https://arxiv.org/pdf/1412.0248); [Skidmore news](https://www.skidmore.edu/news/2015/032315-lopez-wins-prize-for-best-ncaa-picks.php); [JQAS highlights](https://magazine.amstat.org/blog/2015/03/01/jqas-highlights-prediction-methods-for-the-ncaa-mens-basketball-tournament/)
- **EvanMiya (NCAA, commercial site, self-reported).** "Best bets" spread backtests cover 2020-21 onward against lines "at the time of the start of each game" (≈ closing; Caesars/DraftKings). It claims about +33 units per season at 1 unit per bet. The per-season ATS percentages are shown only in images and could not be read. The "best bets" threshold (1.0) was chosen from historical performance against Vegas, so the backtest is not cleanly out of sample. The model was overhauled in 2023 and again in 2025, with tables regenerated. — [EvanMiya blog](https://blog.evanmiya.com/i/138347906/backtesting)
- **FiveThirtyEight.** Its methodology described blending Elo with a RAPTOR talent measure as something that "improves the forecasts" (self-reported, no market comparison found). For 2015-16, CARM-Elo was reportedly back-tested against the Bovada **opening** line, but the results could not be read because the pages now redirect. — [search summary of FiveThirtyEight methodology pages](https://fivethirtyeight.com/methodology/how-our-nba-predictions-work/) (now redirects to abcnews.com)
- **FiveThirtyEight vs betting markets on NBA playoff berths (blog, 2021).** Its forecasts "seem to hold-up OK against betting markets". These are futures, not game lines. — [R-bloggers](https://r-bloggers.com/2021/12/predicting-nba-playoff-berths-fivethirtyeight-vs-betting-markets)
- **Third-party Elo vs NBA spreads (Medium, single partial season 2019-20).** Reported ROI +3.46% "so far". The page returned 403, so the sample size and line type could not be checked. Anecdotal only. — [Medium "Elo Against the Spread"](https://medium.com/sports-analytics/elo-against-the-spread-b70a6cc2210a)

### Inferences
- In NBA, the market spread is the best single public forecast of margin and winner. Team-rating models trail it by a small but statistically significant margin, even against *opening* lines (Manner). Closing lines are normally sharper than opening lines, so the gap against closing lines would likely be larger.
- In NCAA, rating systems (KenPom, Torvik) are close to the market. Their main documented value is as an input that, combined with the market line, gives good probabilities. They are not an independent edge.

### Gaps
- I found no published FiveThirtyEight table of game-level NBA accuracy vs closing lines. The site is shut and the archive could not be fetched. FiveThirtyEight's public GitHub repo `checking-our-work-data` could be joined to historical closing lines to test this directly.
- I found no peer-reviewed multi-season test of KenPom, Sagarin, Massey or ESPN BPI ATS performance vs closing lines.
- No figures were found for SRS or net-rating models vs closing lines specifically.

## 2. Player-level models (RAPM, BPM, EPM, LEBRON, DARKO, lineup/injury models)

### Takeaway
I found **no** peer-reviewed or verifiable out-of-sample evidence that public player-impact metrics (RAPM, BPM, EPM, LEBRON, DARKO) beat NBA betting markets, including around injury news. The one rigorous player-level ML model (Hubáček et al.) was *less* accurate than Pinnacle's closing line.

### Cited Findings
- **Hubáček, Šourek & Železný (2019, International Journal of Forecasting 35(2):783–796).** A convolutional neural network on detailed **player-level** box-score statistics, NBA 2007–2014. The loss function was designed to *decorrelate* the model from bookmaker odds, with bets allocated by modern portfolio theory. They report "positive cumulative profits" on 2007–2014 data, more consistent than the alternatives they tested. The full-text figures were not accessible (paywall). — [IDEAS/RePEc abstract](https://ideas.repec.org/a/eee/intfor/v35y2019i2p783-796.html)
- **The same group's follow-up (Uhrín, Šourek, Hubáček, Železný, arXiv 2107.08827, 2021)** reused this player-level CNN on 16,000 NBA games (2000–2015) against the **Pinnacle closing** moneyline (margin 3.8%). Model accuracy was **0.68 vs bookmaker 0.70**. "The model is not as accurate as the bookmaker, and is thus in a general KL-disadvantage" (KL advantage −0.0146). Pure Kelly and its variant were ruined in 100% of 1,000 simulated runs. Some risk-limited strategies (fractional Kelly, Sharpe-ratio based) ended with a median of 1.2–2.4× bankroll. The authors call these profits made "even in the statistically disadvantageous scenarios" thanks to strategy design, and warn this "does not hold universally". — [arXiv 2107.08827 PDF](https://arxiv.org/pdf/2107.08827)
- **Injury and lineup news.** No academic event study was found. Practitioner sources (not evidence) say NBA lines adjust within seconds of injury or load-management news, and that late scratches move lines sharply minutes before tip-off. — [Action Network injury guide](https://www.actionnetwork.com/education/how-injuries-affect-betting-lines-a-guide-to-market-movement); [Action Network on lineup rule](https://www.actionnetwork.com/nba/nba-rule-change-starting-lineups-sports-betting)

### Inferences
- The best-documented player-level model still trailed Pinnacle's closing line by ~2 accuracy points over 16,000 games. Any profit came from staking or decorrelation tricks on top of a weaker forecast, not from a better forecast.
- Any player-impact edge around late injury news is plausibly a *speed* edge (betting before the line moves). That is not reproducible with free daily data and an accumulator booked hours earlier. This is my inference, not a sourced finding.

### Gaps
- I found no published out-of-sample results of DARKO, EPM, LEBRON or RAPM-based game projections against closing spreads or totals. Their creators publish predictive-accuracy comparisons between metrics, not betting results. Those comparisons were not retrieved here.
- I could not access the exact ROI and test-set size of Hubáček 2019 (paywalled).

## 3. Machine-learning papers reporting NBA/NCAA/Euro betting returns: claims and flaws

### Takeaway
Most basketball ML papers report only accuracy, and the headline numbers (76–94%) come from leakage or other flaws. The few papers that test against real odds either trail the bookmaker (Hubáček/Uhrín: 68% vs 70%) or report big ROI from a **single test season** (Walsh & Joshi). Reviews find no consistent evidence that ML beats basketball markets.

### Cited Findings
- **Walsh & Joshi (2024, Machine Learning with Applications 16; arXiv 2303.06021, 2023).** Models trained on several NBA seasons, with betting tested on **one season** using published odds. Selecting models by **calibration** gave average ROI **+34.69%** vs **−35.17%** when selecting by accuracy (best case +36.93% vs +5.56%). The arXiv preprint version reported very different numbers (110.42% vs 2.98%). A later paper describes the study as covering NBA seasons 2014–2019. The abstract does not state whether the odds were opening or closing, which bookmaker, or the bet count. — [arXiv abstract](https://arxiv.org/abs/2303.06021); [DOAJ record of MLWA version](https://doaj.org/article/2e36e6f3ec6a46b7b54308dee2d11c23); [Univ. of Bath record](https://researchportal.bath.ac.uk/en/publications/machine-learning-for-sports-betting-should-model-selection-be-bas/); [MDPI Information 2026 follow-up](https://www.mdpi.com/2078-2489/17/1/56)
- **Systematic review of ML in sports betting (arXiv 2410.21484, 2024).** Of the basketball studies listed, *none* reports ROI or a bookmaker comparison alongside its accuracy. The reported accuracies are: Chen et al. 2021 XGBoost 91.82% (NBA 2018-19, 2,460 rows); Cao 2012 logistic 69.67%; Lin et al. 2014 RF/LR 65.15%/68.75%; Horvat et al. 2020 kNN 60.82%; Zhang 2021 64.63%; Zhao 2023 GCN+RF 71.54%; Osken & Onay 2022 ~76%; Ni & Lee 2023 RF (NCAA) 85.71%; Jones 2016 88–94%; Lampis 2023 up to 78% (Greek league). Ruiz & Pérez-Cruz 2015 (NCAA, >5,000 games) and Park 2014 (Elo extension) claim "superior profitability" without quantified figures. The review cites Wilkens (2021, tennis): "no significant performance advantage over bookmaker-implied models". — [arXiv 2410.21484](https://arxiv.org/html/2410.21484v1)
- **Bunker & Susnjak (JAIR 2022, 73:1285–1322; arXiv 2019).** Reviews ML match-result prediction in team sports, 1996–2019. It covers algorithms, data and evaluation methods (a general review, not basketball-specific). — [JAIR](https://jair.org/index.php/jair/article/view/13509); [arXiv 1912.11762](https://arxiv.org/pdf/1912.11762)
- **Thabtah, Zhang & Abdelhamid (2019, Annals of Data Science 6(1):103–116).** Built features from 13 NBA game statistics (2018-19 season) with KNN/XGB/SGB/MARS/ELM. Accuracy figures were not retrieved. A secondary description says it uses game statistics, which if taken from the same game would be leakage. Not verified. — [Springer](https://link.springer.com/article/10.1007/s40745-018-00189-x); [MambaNet paper describing it](https://ar5iv.labs.arxiv.org/html/2210.17060)
- **Student project ("Can a student beat the NBA sports betting market?").** 68.2% accuracy and **−0.3% ROI** against lines (LinkedIn summary, low evidence weight). — [LinkedIn](https://fi.linkedin.com/in/dennis-estlander/sv)
- **Common flaws seen in this literature** (each documented above): (a) accuracy instead of calibration or profit (Walsh & Joshi); (b) accuracy figures above ~72% for NBA pre-game prediction, which exceed the market's ~69–70% (Manner; Uhrín et al.) and so imply leakage of in-game or post-game statistics or tiny samples; (c) a single test season (Walsh & Joshi); (d) unspecified or opening rather than closing odds (Walsh & Joshi abstract; Manner used opening); (e) selection thresholds tuned on the backtest period (EvanMiya); (f) profit driven by staking rules on top of a model weaker than the market (Uhrín et al.).

### Inferences
- Pre-game NBA winner accuracy is capped at about 68–70% for both models and the market. Any paper claiming much more is almost certainly leaking post-game information.
- The only peer-reviewed positive-ROI NBA result with a clear market comparison (Hubáček 2019) involves a model *less* accurate than the closing line. Its profit depends on decorrelation and portfolio staking. It does not support the idea that free-data models reliably beat the line.

### Gaps
- The Walsh & Joshi full-text details (odds source, bet count, staking) were not retrieved.
- No Euro-basketball study with ROI against real odds was found.
- Bunker & Thabtah (2019, "A machine learning framework for sport result prediction", Applied Computing and Informatics) was not retrieved in this session.

## 4. Totals and player-prop models (pace, possessions, minutes)

### Takeaway
Academic tests find NBA game totals "very efficient", with only narrow, small-sample anomalies (e.g. unders in week 1 of the season). I found **no peer-reviewed evidence** that player-prop or pace/possession models beat closing prop lines.

### Cited Findings
- **"Early Season NBA Over/Under Bias" (Journal of Prediction Markets 7(2), 2013).** Seasons 2009–2012. The totals market is "generally very efficient", but betting unders in the first week of the season returned 11.1% per game. This comes from a very small sample (≈4 first weeks). — [IDEAS](https://ideas.repec.org/a/buc/jpredm/v7y2013i2p1-9.html); [UWF record](https://ircommons.uwf.edu/esploro/outputs/journalArticle/Early-season-NBA-overunder-bias/99380090347306600)
- **NBA totals 2000-01 to 2007-08 (8 seasons).** Betting the over is "a fair bet", consistent with efficiency. — [The Sport Journal, "NBA gambling inefficiencies: a second look"](https://thesportjournal.org/article/nba-gambling-inefficiencies-a-second-look/)
- **Season win totals (Woodland & Woodland 2015, Int. J. Sport Finance 10(2)).** The NBA win-total market is slightly more efficient than the NFL's, but some over/under strategies were profitable, partly because bettors overweight the previous season. — [IDEAS](https://ideas.repec.org/a/jsf/intjsf/v10y2015i2p160-174.html); [EMU commons](https://commons.emich.edu/accfin_facsch/90)
- **In-play NBA Finals (ISCTE MSc thesis, 2016).** Live markets are "not always efficient" because of rigidities in reacting to events. A thesis, not peer reviewed. — [ISCTE thesis](https://repositorio.iscte-iul.pt/bitstream/10071/13473/1/AndreDias_tese.pdf)
- **Player props.** The search found no academic market-efficiency study of NBA player props. Only sportsbook and affiliate content exists, which is not evidence. — (no peer-reviewed source found)

### Inferences
- A pace and possessions totals model built from free data is competing against a market already found to be efficient over 8+ seasons. The documented anomalies are narrow (week 1) and have not been confirmed out of sample. This fits the reader's own failed basketball totals backtest.

### Gaps
- No published out-of-sample test of minutes-projection or prop models vs closing prop lines was found.
- No study of Sportradar-priced (SportyBet-style) basketball totals or props was found.

## 5. Are public models' accuracy (~66–70%) below or equal to the market's?

### Takeaway
Below. Across two large independent NBA datasets the market is the more accurate forecaster: about 69.2% vs 68.1–68.4% against opening spreads (Manner, 8 seasons), and 70% vs 68% against the Pinnacle closing line (16,000 games). For in-game win probability, ESPN's model is well calibrated but not better than simple logistic models.

### Cited Findings
- Manner (2016): models ≈68.1–68.4% correct vs Las Vegas opening spread ≈69.2%. The models were significantly worse on MSE and MAE. 8 NBA seasons, out-of-sample second halves and playoffs. — [Manner PDF](https://static.uni-graz.at/fileadmin/_Persoenliche_Webseite/manner_hans/Publikationen/NBA_revision2.pdf)
- Uhrín et al. (2021): player-level CNN 0.68 vs Pinnacle closing 0.70, 16,000 NBA games 2000–2015. — [arXiv 2107.08827](https://arxiv.org/pdf/2107.08827)
- **Yeh, Rice & Dubin (2022, The American Statistician 76(3):214–223).** ESPN's real-time NBA win-probability model is "generally well-calibrated" and beats naive models, but does not demonstrate superiority over "relatively simple logistic regression models based on the score difference and relative team strength alone". — [arXiv 2010.00781](https://arxiv.org/abs/2010.00781); [IDEAS](https://ideas.repec.org/a/taf/amstat/v76y2022i3p214-223.html)
- In-game Bayesian vs ESPN, 2018-19 and 2019-20: Brier score 0.1598 vs ESPN 0.1582 (ESPN slightly better overall). — [arXiv 2207.05114](https://arxiv.org/pdf/2207.05114)
- **COVID bubble anomaly.** NBA moneylines were "highly inefficient" in the 2020 bubble (705 games): uniform underdog betting returned ~16.7%, concentrated in underdog odds of +233 to +400. Normal-season NBA markets (12,543 games, 2007–2021) were not flagged. — [arXiv 2109.07581](https://ar5iv.labs.arxiv.org/html/2109.07581)

### Inferences
- A free-data model reaching ~68% winner accuracy is *at best* matching the market, not beating it. Edge comes only from cases where model and market disagree *and* the model is right more often, which no large out-of-sample public study demonstrates for NBA.

### Gaps
- No direct NCAA equivalent with a large sample comparing model and closing-line winner accuracy was found (KenPom evidence is anecdotal; see Q1).

## 6. Hit rates on high-confidence favourites (≥80% win probability) and calibration

### Takeaway
I found no published study reporting basketball model hit rates in the ≥80% band against the market. The evidence that does exist suggests heavy favourites are priced roughly fairly or slightly favourably (the favourite-longshot bias). A well-calibrated 80% favourite wins about 80% of the time, but at short prices that leaves no edge unless the model beats the market's probability.

### Cited Findings
- **Favourite-longshot bias, college basketball and football moneylines (Woodland & Woodland 1994, cited in arXiv 2109.07581).** Clear bias exists, but betting heavy favourites returned "near zero" over several years, i.e. efficient within transaction costs. Berkowitz et al. (2017) also found the bias in college basketball and football. — [arXiv 2109.07581](https://ar5iv.labs.arxiv.org/html/2109.07581)
- **NBA point spreads 1995–2002 (J. Sports Economics 6(4), 2005).** Evidence of overbetting of favourites. Betting big underdogs rejected the null of a fair bet. — [IDEAS](https://ideas.repec.org/a/sae/jospec/v6y2005i4p390-400.html)
- **Cross-sport NBER paper.** "Less risky bets on more favored teams earn higher returns" than bets on underdogs (favourite-longshot pattern). — [NBER conference paper](https://conference.nber.org/conf_papers/f144718.pdf)
- **Calibration of public models.** ESPN's NBA win-probability model is "generally well-calibrated" (Yeh et al. 2022), but the paper's calibration figures are in-game, not pre-game bands. — [arXiv 2010.00781](https://arxiv.org/abs/2010.00781)

### Inferences
- For a reader needing ≥78–82% real hit rates at 1.15–1.45: a 1.25 price after a ~5% margin implies roughly 76–78% fair probability. A model that is merely well calibrated *and* agrees with the market will hit about that rate and lose money to the margin. Beating it requires the model's ≥80% calls to win more often than the market-implied rate, which none of the sources above document for basketball. The favourite-longshot bias means heavy favourites are the *least* overpriced side, which helps a little but has historically returned only "near zero", not a profit.
- The most defensible free-data approach supported by this evidence is to use the market itself (de-margined closing-type odds from sharp books) as the probability estimate and look for Sportradar/SportyBet prices that lag it. This is an inference. Manner and Lopez & Matthews show the market line is the strongest single predictor, but no source here tests "soft book vs sharp book" basketball price gaps.

### Gaps
- No published reliability table (predicted vs observed) for pre-game NBA or NCAA favourites at ≥80% from FiveThirtyEight, ESPN BPI or KenPom was retrieved.
- No study of SportyBet or Sportradar basketball price accuracy vs sharp closing lines was found.
