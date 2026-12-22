# Basketball, volleyball and handball: backtest and live picker (21 Dec 2026)

**Scripts** (run from `oddsportal_bt/`):
- `court_sports_backtest.py` runs the backtest on every game and writes `reports/court_sports_calib.json`.
- `court_sports_anchor.py` runs the selection test against bookmaker prices and adds the `anchor` section to the same file.
- `court_sports_picks.py` is the live picker. It writes `reports/extra_picks_court_{date}.json`.

**Data:** Flashscore results in `tracking/fs_sports/fs_sports.db`, which is free and needs no login. OddsPortal closing prices in `op_backtest.db` are used only for the selection test.

## Bottom line
- **Basketball: no Tier 1, and practically nothing playable.**
  - Over all games our model is honest: a model chance of 80% wins about 82%, and 85% wins about 87.5%.
  - But the legs the picker would actually take are the games where we disagree with the bookmaker. Those win at the **bookmaker's** rate, not ours.
  - Example: totals Over at a model chance of 85% won 78.4%. The bookmaker said 78%.
  - This repeats the December finding: basketball has no edge on our own model.
  - A few handicap "+points" legs reach Tier 2 on paper (about 78–81%), but almost all of them fail the value gate (rate × price ≥ 1.02).
- **Volleyball: the backtest passes for many markets, but every leg is capped at Tier 2.**
  - Passing markets: team to win a set, winner, set handicap, no 5th set, and 1st set winner.
  - The cap is there because the selection test can't be done properly: there are no clean pre-match prices.
  - Basketball shows that the selection effect is large.
- **Handball: 1X2 and Double Chance pass at 80%+ (Tier 2 cap, for the same reason).**
  - 1st-half 1X2 fails because there are too few games.
  - SportyBet's totals are single 50/50 lines, so they are not usable.
  - Most of SportyBet's handball leagues (Denmark Herreligaen, France, Spain) are not in our data.
- **Today's legs:** 7 legs in the file, 0 of them Tier 1.
  - Two volleyball "to win a set" legs pass the value gate.
  - The five basketball handicap legs all fail the value gate.

## What SportyBet offers at short prices (1.20–1.45), checked live on 21 Dec
We sampled 60 basketball events and every volleyball and handball event for the next 48 hours.

- **Basketball:**
  - Winner incl. OT (219), 1X2 (1) and Draw No Bet (11) for favourites.
  - The alternative ladders: totals incl. OT (225, about 13 lines per game) and handicaps incl. OT (223).
  - Quarter and half 1X2 / DNB for the home side.
  - "Home/Away team to win both halves: No" (48/49).
  - Team totals (227/228) and 1st-half totals have no short prices.
- **Volleyball:**
  - Total sets Over 3.5 / Under 4.5 (314).
  - Will there be a 4th set: Yes (525). Will there be a 5th set: No (526).
  - Winner (186), 1st set winner (202), team to win a set: Yes (192/193), and the set handicap (188).
- **Handball:**
  - Double Chance (10), 1X2 (1) and 1st half 1X2 (60).
  - Totals and handicaps are one near-50/50 line each, as before.

## SportyBet settlement rules (read from the saved copy of sportybet.com/ng/help?nav=sports, 20 Dec)
- **Basketball:**
  - "Markets do not consider overtime unless otherwise stated."
  - Winner, Over/Under, Handicap and Home/Away Over/Under *(incl. overtime)* include OT.
  - 1X2, Over/Under, DNB, Handicap and quarter markets are regular time only.
  - In the 2nd-half markets, some versions include OT and some don't.
  - If a game ends tied with no OT played, Winner incl. OT is void.
- **Volleyball:**
  - "Golden set is not considered in any of the mentioned markets."
  - Matches that are not finished: undecided markets are void.
  - Sets 1–4 are played to 25 points and the 5th set to 15.
- **Handball:**
  - Markets are "at full time". The data uses regular-time scores.
  - A separate "Winner incl. overtime & penalty" market exists.

## Data checks (fs_sports.db)
- **Basketball:** 131,648 finished games.
  - Period sums equal the final score in 131,593 of them. 54 have no period scores.
  - All 5,930 games that went to overtime were tied after regulation, except 8.
  - `home_reg`/`away_reg` hold the regulation score.
  - 15 duplicates were removed, along with forfeits and 1 corrupt row.
  - NCAA stores halves in quarter slots, which doesn't matter for the full-game markets.
- **Volleyball:** 31,446 games.
  - Set winners match the final score in 31,404 of them.
  - 42 were dropped: missing set scores, or not best of 5.
  - 38 duplicates were removed.
- **Handball:** 9,909 games.
  - Period sums equal the final score, or the regulation score where the game went to OT or penalties.
  - 26 games without halves were dropped.
  - Draws are 6.9% of games.

## Method
- **Basketball and handball:** a points model kept per competition. It tracks the league scoring level, the home edge, and each team's attack and defence, updated after every game.
  - The step size was tuned on TRAIN only (0.075 for both sports).
  - The spread is a running average for each competition.
  - The error shape (2,001 residual quantiles) was fitted on TRAIN.
- **Volleyball:** a set-by-set Elo for each competition (k = 0.15, tuned on TRAIN).
  - Match markets are computed from the per-set chance, then corrected by a logistic calibration fitted on TRAIN.
  - The uncorrected version was over-confident by 3–6 points.
- **Time split:** TRAIN is the earliest 65% of games and TEST the latest 35%. TEST starts on:
  - basketball: 22 Feb 2025
  - volleyball: 25 Jan 2025
  - handball: 21 Dec 2024
- **Pass rule:**
  - Tier 1: every band from the threshold up wins at least 82% with n ≥ 200, and the TEST games pooled from that band up (n ≥ 100) also win at least 82%.
  - Tier 2: the same test at 78%.

## Results over all games
"Real win rate" is shown by model band. TEST is pooled from the Tier 1 threshold up.

| Sport | Market | Tier 1 from | TEST (n) | 0.70 | 0.75 | 0.80 | 0.85 | 0.90+ |
|---|---|---|---|---|---|---|---|---|
| Basketball | Winner incl. OT, home | 0.80 | 88.7% (10,371) | 71.5% | 76.4% | 82.4% | 87.7% | 95.3% |
| Basketball | Winner incl. OT, away | 0.85 | 91.4% (1,646) | 71.2% | 76.2% | 81.7% | 88.0% | 95.6% |
| Basketball | 1X2 regular time, home | 0.85 | 91.5% (6,549) | 69.9% | 74.5% | 81.1% | 86.3% | 94.7% |
| Basketball | 1X2 regular time, away | 0.85 | 90.8% (1,516) | 69.8% | 74.0% | 80.4% | 87.6% | 95.0% |
| Basketball | Alt. total incl. OT, Over / Under | 0.80 | 87.3% / 87.5% (130k) | 72.4% | 77.4% | 82.4% | 87.5% | 92.5% |
| Basketball | Alt. handicap incl. OT, + points | 0.80 | 87.6% (239k legs) | 72.5% | 77.4% | 82.4% | 87.4% | 92.4% |
| Basketball | Alt. handicap incl. OT, − points | 0.80 | 87.4% (20.6k) | 72.5% | 78.1% | 83.7% | 89.1% | 94.5% |
| Volleyball | Home to win a set | 0.80 | 93.1% (6,590) | 72.3% | 79.6% | 82.3% | 88.4% | 95.9% |
| Volleyball | Away to win a set | 0.80 | 92.0% (4,565) | 73.7% | 79.1% | 83.2% | 87.9% | 95.6% |
| Volleyball | Winner, home | 0.85 | 93.0% (2,188) | 72.5% | 78.2% | 81.6% | 87.3% | 95.2% |
| Volleyball | Winner, away | 0.85 | 91.8% (1,176) | 72.5% | 77.1% | 81.7% | 86.5% | 95.1% |
| Volleyball | Total sets Under 4.5 (no 5th set) | 0.85 | 89.5% (2,797) | 72.2% | 76.7% | 81.9% | 87.0% | 93.2% |
| Volleyball | Set handicap home +1.5 | 0.80 | 90.5% (4,173) | 73.1% | 76.5% | 82.2% | 87.2% | 95.1% |
| Volleyball | Set handicap away +1.5 | 0.85 | 91.6% (1,983) | 75.0% | 78.0% | 81.9% | 86.5% | 94.7% |
| Volleyball | Set handicap home −1.5 | 0.85 | 89.9% (1,096) | 71.9% | 78.6% | 81.9% | 86.2% | 94.4% |
| Volleyball | Set handicap away −1.5 | 0.80 | 87.7% (798) | 70.1% | 79.2% | 83.5% | 86.6% | 94.9% |
| Volleyball | 1st set winner, home / away | 0.80 | 86.7% (1,619) / 87.5% (730) | 71.5% | 77.0% | 82.6% | 86.8% | 91.8% |
| Volleyball | Total sets Over 3.5 / 4th set Yes | — | — | never reaches 70% after calibration (the raw model's "70%" won 64%) | | | | |
| Handball | 1X2 home | 0.80 | 89.2% (566) | 74.8% | 78.5% | 85.7% | 86.7% | 95.3% |
| Handball | 1X2 away | 0.90+ | 96.6% (147) | 76.9% | 80.1% | 83.2% | 94.8% | 97.0% |
| Handball | Double Chance 1X | 0.80 | 92.6% (813) | 73.1% | 78.8% | 86.9% | 91.4% | 95.9% |
| Handball | Double Chance X2 | 0.80 | 93.3% (416) | 76.5% | 80.1% | 85.5% | 90.9% | 99.3% |
| Handball | Double Chance 12 | 0.90+ | 91.7% (3,181) | – | – | – | 90.1% | 91.7% |
| Handball | 1st half 1X2 home / away | FAIL | n < 200 in the high bands | 73.5% | 77.1% | 80.5% | 88.3% | 98.2% |

**Caveat on the basketball alternative lines:** the test line was placed around our own prediction. So a pass only shows that the error shape is right, as it was bound to be.

**Weak competitions** (at least 100 legs from the threshold up, winning under 82%; the picker caps or excludes them):
- Basketball, handicap − points: KBL 73%, NBA 78%, Argentina Liga A 80%.
- Basketball, 1X2 home: NBA 80%.
- Volleyball, 1st set home: Poland Tauron Liga 77%, Japan SV League 77%, Italy Serie A1 Women 82%.
- Volleyball, winner home: Italy Serie A2 81%.
- Handball, 1X2 home: Sweden Handbollsligan 81%.
- Competitions with fewer than 100 legs are capped at Tier 2.

## Selection test: the legs the picker would really take
- **Method:** each OddsPortal game is joined to its Flashscore game: 36,392 basketball, 2,052 volleyball and 1,154 handball.
- **The market's chance** is the median of the de-margined closing prices. For the alternative lines it comes from the market's main line, using the same error shape.
- **A leg counts** only when our chance is 0–15 points above the market's and the market's chance is at most 0.80, which is the same rule as live.

| Basketball market | Model band 0.80 | 0.85 | 0.90+ | Market said |
|---|---|---|---|---|
| Total Over | 76.1% (3,870) | 78.4% (1,340) | 79.5% (234) | 76% / 78% / 79% |
| Total Under | 78.6% (4,315) | 79.9% (1,402) | 79.0% (167) | 76% / 78% / 79% |
| Handicap + points | 76.0% (7,748) | 78.2% (3,498) | 80.8% (819) | 76% / 78% / 79% |
| Handicap − points | 80.0% (1,133) | 84.6% (356) | 87.5% (48) | 75% / 77% / 79% |
| Winner home | 77.6% (805) | 82.9% (269) | 85.7% (28) | 75% / 77% / 79% |
| Winner away | 81.4% (333) | 78.6% (103) | 80% (10) | 75% / 77% / 78% |

- **The selected basketball legs win at the bookmaker's rate.**
  - At those rates, a price of about 1.20–1.30 fails the value gate.
  - Under the formal rule, only "handicap + points" reaches Tier 2, from the 0.85 band.
- **Volleyball winner and handball 1X2 / Double Chance:** only 20–50 legs per band, using one book's partly in-play closing price.
  - Pooled from 0.80 up, the rates were 80–84% for volleyball and about 79% for handball.
  - That is too few legs to decide anything. So **every volleyball and handball leg is capped at Tier 2** until a real selection test can be run.
  - That test becomes possible once the SportyBet price archive and the Sportradar results have joined about 2–3 months of games.

## Live picker: court_sports_picks.py
- **Competition:** found through `comp_map.json`. Competitions not in our data are skipped.
- **Game matching:** the SportyBet event must match exactly one Flashscore fixture in that competition. It has to start within 3 hours and both team names must be similar. Otherwise the event is skipped.
  - 87 basketball, 8 volleyball and 9 handball events were matched and checked by eye.
  - Examples: "Samsung Thunders → Seoul Thunders" and "Incheon Jumbos → KAL Jumbos".
- **Leg rules:** price 1.20–1.70, and our chance 0–15 points above SportyBet's `probability`.
- **Tier:** set by the band rule, the competition cap and the selection-test cap.
- **One leg per game and leg type:** the highest qualifying price.
- **Value gate:** the picker prints it, but longshot.py / book_batch enforce it.

**21 Dec run** (events from today to 22 Dec):

| Tier | Kick-off | Game | Leg | Price | Model | SportyBet | Backtest | Value |
|---|---|---|---|---|---|---|---|---|
| 2 | 21 Dec 17:30 | Bks Bielsko-Biala v KS Palac Bydgoszcz (Poland women) | Bydgoszcz to win a set | 1.22 | 88% | 78% | 87.9% | 1.07 ok |
| 2 | 21 Dec 20:30 | KS Rzeszow v LKS Lodz (Poland women) | Lodz to win a set | 1.23 | 83% | 77% | 83.2% | 1.02 ok |
| 2 | 22 Dec 04:30 | LA Clippers v Denver Nuggets | Clippers +20.5 | 1.26 | 92% | 77% | 80.8% | 1.018 fails |
| 2 | 22 Dec 01:00 | Charlotte v Philadelphia | Charlotte +11.5 | 1.25 | 86% | 78% | 78.2% | fails |
| 2 | 22 Dec 01:00 | Cleveland v New York | Knicks +10.5 | 1.30 | 85% | 75% | 78.2% | 1.017 fails |
| 2 | 22 Dec 02:00 | Minnesota v Phoenix | Suns +19.5 | 1.25 | 86% | 78% | 78.2% | fails |
| 2 | 22 Dec 04:00 | LA Lakers v Indiana | Pacers +18.5 | 1.30 | 85% | 75% | 78.2% | 1.017 fails |

**Plainly: 0 Tier 1 legs from these three sports today.**

## Not done / next
- Not yet read by longshot.py. That needs wiring, like `extra_picks_darts`.
- Handball top leagues (Denmark Herreligaen, France Starligue/Proligue, Spain Asobal) and volleyball France Ligue A/B are not in fs_sports.db. Run `collect_fs_sports.py` for them.
- Basketball quarter/half markets and "win both halves: No" were not tested. The selection result above makes an edge unlikely.
- Re-run the backtest and anchor scripts after new data is collected. The picker uses the fixtures stored in fs_sports.db, so collect the current season daily before running it.
