---
name: fd-calibration
description: "Football-data.co.uk backtest (53k matches, 2026-12-19) that now sets the tier of football stat legs, and what it showed"
metadata:
  node_type: memory
  type: project
  originSessionId: 822fa1be-f9d5-4c0d-b21a-ba14c44b487a
  modified: 2026-12-20T02:04:11.830Z
---

Added on 2026-12-19 at the user's request ("use free resources to validate"):
- tracking/fdata/ holds the football-data.co.uk CSVs: 22 leagues, seasons 2019/20-2025/26, about 53k matches. The download needs `curl -L` because www redirects to the bare domain.
- oddsportal_bt/fd_backtest.py writes reports/fd_calib.json: the real win rate by leg type and model-chance band.
- longshot.py tier_of() uses fd_calib when a band has 200 or more games. The small tracker can only veto a type it shows losing.

Findings:
- Our football model is well calibrated for team-goal unders, corner overs and unders, full-time bookings and first-half team-goal unders. A model chance of 80%+ really wins 82-85%, and 85%+ wins about 87-88%.
- First-half match goals Over 0.5 is overconfident: a model chance of 80-85% wins only about 75%. Our tracker's 13/14 on it was luck.

Hockey (oddsportal_bt/nhl_backtest.py, free NHL API, 6,560 games, regular time; writes reports/nhl_calib.json): the hockey model is slightly overconfident. A team Under at model 80-85% really wins about 79%, at 85%+ about 82.7%, at 90%+ about 85.6%. Match Unders never reach 82%. So hockey is Tier 1 only for a team Under with a model chance of 85%+. That fits the tracker's 47/60 (78%).

Basketball (checked 2026-12-19 at the user's request, with oddsportal_bt/bk_totals_bt.py and bk_model_bt.py on about 14k OddsPortal games, judged on old seasons and tested on the newest):
- Totals rules that profit on old seasons fail on new ones: for example, Unders at a 5-20% edge went +14% then −9%. Only 1 of 32 model rules held in both periods, and that one was small.
- Strong favourites (fair chance 78-86%) win about 85% against 81% fair, but the price is too short (about 1.15) and they still lose about 2%.
- On the tracker, our basketball legs won 68.2% against 67.9% implied, so no edge. Live basketball went 3/7.
- So basketball legs are never Tier 1 on our own model. A heavy moneyline favourite is acceptable only as a short-priced leg.

European hockey (2026-12-19, oddsportal_bt/eu_hockey_backtest.py; writes reports/euhockey_calib.json):
- Data: OddsPortal, 30,410 games across 16 leagues, settled on regular time. The check passes: 21.4% of games are level after 60 minutes.
- collect.py needed hockey-only fixes to keep overtime games (stage 10, text "OT") and shootout games (stage 11, text "pen.").
- The model is well calibrated, and train matches TEST:
  - Team Under: 80% → 81.5%, 85% → 86.3%, 90%+ → 90.9%.
  - Match Under: 80% → 82.4%, 85% → 85.9%.
  - Team Over: 85% → 84%.
- Weak cells: match Under in DEL, DEL2, Denmark, Slovakia and AHL (73-79%); team Over in Liiga, SHL, KHL, VHL and the Czech league (77-80%).
- Regular-time favourites: no edge.
- longshot.py hk_tier() rules:
  - NHL legs use nhl_calib.
  - Backtested leagues use the pooled band rate, capped by the league's own 80%+ row.
  - Leagues never backtested (ECHL, France, Poland, Erste, Alps, UK) are capped at Tier 2.

Tennis (2026-12-19, oddsportal_bt/tennis_backtest.py; writes reports/tennis_calib.json):
- Data: tennis-data.co.uk ATP and WTA files with closing prices for 2016-2026. The file links now sit under /hrjk-85HytOjkhth76j_ygh4jf7/{year}/{year}.xlsx. Challenger results for 2018-2026 come from stats.tennismylife.org/data/{y}_challenger.csv, which the user found. All files are in tracking/tdata.
- JeffSackmann's tennis_atp and tennis_wta repos have been removed from GitHub. tennisdata.app returns 403.
- The model was fitted on 2016-22 and tested on 2023-26.
- Player-games Over is under-confident, which is good: a model chance of about 82% really wins 87-88%, on the tour and in Challengers alike. That makes it Tier 1 material.
- Match-games Over is about calibrated: 82% → 80%.
- Player-games Under is over-confident: 82% → 78%.
- Favourites beat their fair chance by 1-3 points but still lose 1-4% at average prices.

Rule added 2026-12-19, after the Osasuna leg (first-half home bookings Under 1.5) sank QUNJGR, J5819S, X6NMC1 and MM4K5F:
- A leg type is Tier 1 only if a large backtest covers it (fd/nhl/euhockey calib, tennis_calib, the OddsPortal favourites check).
- Types backed only by the tracker are capped at Tier 2. First-half bookings are one: football-data has no half-time cards.
- This is enforced in tiers.py (the BIG set) and in longshot.py tier_of().
- Update 2026-12-20: the FootyStats test (below) now validates 1H team bookings in 22 leagues, so they can be Tier 1 there.

FootyStats (2026-12-19, oddsportal_bt/fs_1h_cards_test.py; writes reports/fs_1h_cards_calib.json; data in tracking/footystats):
- Its API has first-half cards and corners, goal kicks, throw-ins, offsides, fouls, xG and prices for many markets.
- The free key "example" (api.football-data-api.com) serves only the EPL, seasons 2007/08-2025/26. Other leagues and the current season need a paid plan; the user would need to check the price.
- EPL first-half TEAM bookings Under (mostly the 1.5 line) is well calibrated: model 80% → 85%, 85% → 89% (2,660 matches).
- First-half MATCH bookings Under 1.5 is over-confident: 80% → 69%.
- EPL only, so first-half bookings stay capped at Tier 2 elsewhere (Osasuna was La Liga).

FootyStats Premium (the user subscribed on 2026-12-20; 110 Match CSVs, 22 leagues × 5 seasons, in tracking/footystats/csv; DOWNLOAD_LIST.md lists them):
- oddsportal_bt/fs_backtest.py replays the LIVE model2 (fb_model2.json) on 31,862 matches and writes reports/fs_calib.json. TEST is from 2025-07 and matches train everywhere.
- 1H TEAM bookings Under: 80% → 85.8%, so it is Tier 1 again. The Osasuna loss was variance.
- 1H MATCH bookings Over is weak (66-79% by league).
- Shots on target: team Under 80% → 86.5%; match Under 80% → 87.8%; Overs about 81-82% at 80%.
- Weak cells by league: match fouls Under and match goals Over in many leagues; match cards Under in Portugal, Segunda and Greece.
- longshot.py fs_tier() maps marketId to stat/period/who (MKS) and SportyBet league to its FootyStats slug (FS_LG). It uses the pooled band rate, capped by the league's 80%+ row. This overrides fd_calib and the tracker for those 22 leagues.
- Effect: the Tier 1 pool for 20 Dec went from 14 to 23 legs, 9 of them SoT Unders.
- longshot.py also accepts LS_DATE=YYYY-MM-DD to read another day's scan files.

Untested-market sweep (2026-12-20, oddsportal_bt/gaps_backtest.py; writes reports/gaps_calib.json and gaps_t1_rules.json; the summary is in tracking/TESTED_MARKETS.md):
- Pass, football: AH +1.5, Double Chance, win to nil No, team score both halves No, 2H team Under 1.5, 2H match Over 0.5 and Under 2.5, multigoals 0-4/1-5/1-6, team no goal in the first 10-30 min.
- Pass, football stats (form model): total shots, 2H bookings, booking points, "most SOT/shots/corners" with the draw included.
- Pass, hockey: GG, period 2/3 Over 0.5, AH home +1.5 at 85%+, DC 1X.
- Pass, tennis: 1st set Over 7.5 and Under 12.5, favourite wins the 1st set, favourite to win a set.
- Fail: GG/NG in football, match early-goal windows, underdog to win a set, hockey DC X2 and period Unders.
- The goal markets were priced from bookmaker odds, so they prove the win rate but not an edge, and they are often under the 1.20 floor.
- Football passes went live on 2026-12-20 in oddsportal_bt/gap_picks.py, which writes reports/gap_picks_{date}.json for longshot.py:
  - Run gap_picks.py before longshot.py.
  - Leg rules: price 1.20 or more, our chance 0-15 points above SportyBet's own, and leagues outside the 22 backtested ones capped at Tier 2.
  - Total shots stay unwired: SportyBet counts blocked shots, and our data did not.
  - Hockey and tennis passes are not wired yet.
- First run: 18 Tier 1 legs, almost all priced at about 1.20, where our chance is close to SportyBet's own and the backtest band really wins 83-84%.

Volleyball, handball and rugby (2026-12-20, oddsportal_bt/others_backtest.py; OddsPortal 2024/25-2026/27; results in gaps_calib.json; summary in tracking/TESTED_MARKETS.md):
- Handball: team, match and 1H totals plus handicaps all pass at 80-85%+ (88-95% real), as do Double Chance and favourites from odds.
- Rugby: team and match total Over, 1H totals and home handicaps pass. Away handicaps and favourites fail. The sample is only 803 matches.
- Volleyball: favourite to win a set (90%+ → 94%), favourite wins and underdog to win a set (85%+) pass. Set-count markets fail.
- We have no historical totals or handicap prices for these sports, so the test only shows the model is honest across all games, not on the games we would pick.
- Later the same day, they were not wired into live picking:
  - SportyBet prices only one near-50/50 line per handball market, so no 80%+ leg appears at 1.20+.
  - OddsPortal closing prices for these sports look partly in-play: favourites beat "fair" by 5-7 points, against 1-3 for clean tennis prices. So every odds-based result there (DC, favourites, volleyball sets) is untrusted.
  - An odds-free form check put handball favourites at 80-90% → about 80% real (Tier 2).
  - Lesson: check SportyBet's offered lines and prices BEFORE modelling a new sport.

Cricket (2026-12-20, cricket_backtest.py and cricket_picks.py; Cricsheet, 12.5k matches):
- T20 per-over "no dismissal" fails (75-81%, about the price).
- T20 "both teams to score X" passes on the model (80%+ → 89.7%).
- Live, the BBL shows no edge: both teams reach 140 in about 70% of games, so SportyBet's 1.30 is fair.
- The IPL is where it works (86-90% of games reach 140), so expect legs from March to May.
- Wired into longshot.py, but found 0 legs on 20 Dec.
- To do before the IPL: a separate run spread for each competition (the pooled ±42 is too wide).

Rule added 2026-12-20, prompted by the Adelaide (A-League) leg on V64MXD:
- A football leg in a league outside our backtest data (the 22 FS_LG leagues) is capped at Tier 2, on every path.
- longshot.py tier_of() now enforces this. It previously checked the leg type only.
- Older picks must be rechecked against the current rules before they are merged into a new ticket.
- V64MXD was rebooked without the Adelaide leg as M8GP8S: 37 legs, odds 5,609.

Caveat: these rates cover all games. The legs we pick are the ones where SportyBet's price disagrees with the model, so their true rate may be a little lower. Related: [[betting-tracker-scorecard]], [[calculated-risk-plan]].

Flashscore stat markets (2026-12-20):
- Scripts: oddsportal_bt/fl_backtest.py (32k games, 22 leagues, FT and 1H) and fl_sr_compare.py (1,558 games present in both Flashscore and Sportradar).
- Passing:
  - 1H corners
  - 1H SOT
  - offsides Unders
  - offsides Overs, from the 0.85 band only
- Corners are identical in both feeds.
- Throw-ins disagree between the feeds (Sportradar counts about 1.1 fewer; only 28% identical), so they are capped at Tier 2.
- longshot.py fl_tier() reads reports/fl_calib.json.
- fb_stats_picks.py now also writes fb_stats_every_{date}.json (every leg per game; `--min-gap 0` applies the 0–15-point rule), and longshot.py reads it.
- The combined Tier 1 ticket MWXMTC (37 legs, odds 7,059, booked 2026-12-20 ~08:45) replaced M8GP8S.
  - It adds Heidenheim 1H home corners U4.5, Freiburg 1H home bookings U1.5, and Thun v Sion 1H Sion U1.5.
  - It drops 3 legs whose price fell below 1.20.
  - Builder: book_tier1_all.py.
- Details are in tracking/TESTED_MARKETS.md.

NHL player props (2026-12-20):
- Data: nhl_props_backtest.py on 10,348 games, 2018/19–2026/27.
- Tier 1 passes:
  - shots on goal 2+ at a model chance of 85%+
  - goalie saves 16+ (from 80%), 18+ and 20+ (from 85%)
- Points, assists, shots 3+, and saves 22+ and above: not Tier 1.
- Live picker: nhl_props_picks.py, which longshot.py reads.
- Structural finding on 20 Dec: props at 85%+ are priced 1.11–1.18, below the 1.20 floor, and SportyBet's own probability is close to ours there.
- Props carry about 27% margin (the outcome field `probability` is SportyBet's no-margin chance).
- Data facts are in [[sportybet-settlement-rules]].

Tests of 20 Dec 2026, evening (details in tracking/TESTED_MARKETS.md, bottom section):
- Darts 180s total/player Over/Under: Tier 1 from 0.80 (World Championship caps: Unders strong, Overs only 0.85/0.90+, round 3+ Unders Tier 2). Sets, 1st-set legs, most 180s fail.
- Goal kicks: away Over 5.5 and home Under 10.5 pass, but SportyBet lists them on about 4 games a day at 1.39+. Almost no legs.
- NFL: some props pass on paper, but SportyBet uses one 50/50 line per player, so there are no usable legs. NFL player props have no void if a player doesn't play.
- MoneyPuck xG: NHL team Under Tier 1 from 0.80 (was 0.85). Tennis serve stats: new Tier 1 legs on match games Over (0.85+) and 1st set Over 8.5 (0.80+).
- None wired yet.

Darts (wired 2026-12-20, user asked): oddsportal_bt/darts_picks.py -> longshot.py. 180s markets 384/385/386 + 1264 No. Tier = strictest of the overall band, the World Championship format cell (n < 200 -> Tier 2) and the live rules. Only PDC World Championship events are scored; other formats are not wired yet. Only about 5,900 matches have 180s.

Tests of 21 Dec 2026 (details in tracking/TESTED_MARKETS.md, bottom): UTR tennis winner/1st set/to win a set Tier 1; snooker fav and futsal fav Tier 1; table tennis no edge; basketball NO EDGE on picked legs (win at bookmaker rate); volleyball/handball capped Tier 2; non-NHL hockey totals + GG Tier 1, but hockey/rugby handicaps, DC, winner NO EDGE vs real closing prices (blocked); rugby totals Tier 1; baseball none; NCAA bowls Tier 2. Lesson: test picked legs against real closing prices before trusting result/handicap passes.

- 22 Dec 2026: 61 extra football leagues (Flashscore, 81.7k games) backtested with fl_more_backtest.py. Every league has 11-23 league-proven stat markets; Tier 1 needs pooled band AND league own record >= 82% (n>=200, TEST >= 82%), longshot.flm_tier(). Cards capped Tier 2, Campeonato de Portugal excluded. Details: tracking/TESTED_MARKETS.md.
- 2026-12-22 basketball consensus rule (bk_consensus_picks.py): consensus fair >=0.80 wins 83-94% (Tier 1 strength), but SportyBet prices those favourites BELOW fair (1.05-1.17), so 0 legs pass price>=1.20 + value gate. Basketball stays no-booking unless SportyBet lags the consensus.
- 2026-12-22 basketball alt lines (bk_alt_bt.py): FT total Unders at book-fair 0.78-0.84 win 82.5-88% (only +EV group); live SportyBet short alt lines carry ~4% margin -> 0 Tier 1 legs today (bk_alt_picks.py).
- 2026-12-22 ESPN BPI basketball (espn_bpi_bt.py, 13.3k games): ESPN fav >=90% and >= market wins 97.2% (n=217, market 90.5%) = Tier 1 quality, but SportyBet prices those at 1.01-1.06 so value gate (needs >=1.072) blocks all; espn_picks.py runs it live.
- 22 Dec all-sports sweep (TESTED_MARKETS.md last section): every short-priced SportyBet market in every sport is now tested or has a stated reason. New Tier 1: cricket "player to score 50: No" (model 0.825+ → 85–90%). New Tier 2: volleyball "exactly N sets: No". Football goal bounds / excluded goals / goals-in-a-row / lead-by-N pass on accuracy but SportyBet prices them fair (best value 1.01). Cricket ducks/catch/run outs/powerplay, table-tennis extra points, darts winner, penalty awarded: FAIL.
- Kalshi: market-list `previous_*` prices are post-game (24h before download), so never use them. Use kalshi_candles.py → tracking/kalshi_pre (pre-start candle).
- 2026-12-22 Kalshi on real pre-game prices (655k, Oct 21–Dec 22): calibrated within ~1–2 pts in every sport/family (no edge betting Kalshi). Use Kalshi price as a 'true chance' for SportyBet value checks, but Kalshi-vs-SportyBet disagreement legs are unproven → Tier 2 cap until tested on the SportyBet archive overlap.
- 2026-12-22 Kalshi on real pre-game prices (655k, Oct 21–Dec 22): calibrated within ~1–2 pts in every sport/family (no edge betting Kalshi). Use Kalshi price as a 'true chance' for SportyBet value checks, but Kalshi-vs-SportyBet disagreement legs are unproven → Tier 2 cap until tested on the SportyBet archive overlap.

2026-12-24: added Jamaica, Iraq Stars League, Albania, Bahrain (SportyBet "Bahrain - Premier League" = Flashscore bahrain/premier-league; "First Division" is the 2nd tier, NOT covered)
and the alias "United Arab Emirates - Arabian Gulf League" (SportyBet's current name; it was untiered only by the name) to
collect_fs_more_leagues.py LEAGUES; fl_more_backtest.py rerun (70 leagues). Goals team Under passes in all four (91.9-94.8%,
TEST 90-95%); match Over 1.5 passes only in the model 0.85 band (pool 82.7%), team Over 0.5 fails in all four (74-78%).
Cups (Israel State Cup, Kuwait Emir Cup) cannot be backtested on league data: keep them out.

- 2026-12-24 audit: every backtest now counts one leg per match (calib_util.Calib) and writes TEST keys; fl_backtest was pooling 88 leagues (fixed to 22); fd_calib replays the OLD model so it caps Tier 2. Tier 1 cells: fs 61->58, fl 80->75, fl_more 72->69, nhl 8->5.

## FootyStats batch 3 (25 Dec 2026): 22 -> 50 leagues
User downloaded 86 more Match CSVs (28 leagues x 3 seasons 2023/24-2025/26, + Spain Primera RFEF 2025/26, + Campeonato
de Portugal A partial). All checked: complete, corners/cards/shots real (no fake zeros); Spain RFEF and CdP have no cards.
fs_backtest.py re-run on 60,542 matches / 52 files-leagues. Pooled bands moved < 1.5 points, NO band changed tier:
the live model2 is as calibrated on the 28 unseen leagues as on the original 22 (true out-of-sample check).
Per league (model 80%+, n>=200, TEST>=82%): 14-18 of ~21 markets pass in each new league; the usual failures are
goals Over, cards tot Over, fouls tot Under, sot tot Over (same as the old 22).
longshot.py FS_LG now has 51 SportyBet names (Campeonato de Portugal left out: 84 games). gk_backtest.py keeps its own
22 leagues (UTID). Old calibration: scratchpad only. Reminder: est_live (football w=0.07) still pulls these legs to
SportyBet's own chance for the value gate, so more leagues = more candidates, not automatically more bookable legs.
- 26 Dec 2026: table tennis player model (1 yr SportyBet results, 399k matches) loses to SportyBet's prices (log loss worse; value legs return 0.94) -> no TT edge. MODUS darts 180 model (modussuperseries.com, 20k matches) calibrated within 1.4 pts; value untestable until SportyBet MODUS prices are archived (Jan 2027).
