# Tennis on Sportradar data: UTR Pro Tennis Tour, WTA, WTA 125K (tested 21 Dec 2026)

Scripts: `oddsportal_bt/tennis_utr_backtest.py` (backtest) and `oddsportal_bt/tennis_utr_picks.py` (live picker).
Results: `oddsportal_bt/reports/tennis_utr_calib.json` and `oddsportal_bt/reports/tennis_utr_backtest_out.txt`.
Nothing was booked.

## Short answer
- **UTR Pro Tennis Tour (men and women) passes Tier 1** in the markets SportyBet actually offers on UTR:
  match winner, 1st set winner and (women) correct score 2:0.
- **But SportyBet's UTR prices are sharp.** On 21 Dec, no UTR leg was both 70%+ in our model and inside the rule
  "our chance 0–15 points above SportyBet's, price ≥ 1.20". There were **0 qualifying legs today**.
- **WTA / WTA 125K:** winner, 1st set winner, correct score, total sets and total games all FAIL. Some games markets
  pass, but only line by line: 1st set Over 7.5, 1st set Under 12.5 and player games Under 15.5. The WTA is
  off-season now. Those legs come back in January.
- **ITF, Challenger, ATP:** there is no Sportradar data for these in `sr_tennis.db`. SportyBet's ITF events also
  carry non-Sportradar ids (sr:match:1111111…), so the picker skips them. ATP stays with `tennis_model.py`.

## What SportyBet offers (checked live 21 Dec 2026, 87 tennis events)
| Tour | Markets on the event | Short prices (1.20–1.45) seen |
|---|---|---|
| UTR Men / Women | only 3: Winner (186), 1st set winner (202), Correct score (199) | winner, 1st set winner, CS 2:0 |
| ITF | 1–2: Winner, sometimes 1st set winner | winner, 1st set winner |
| United Cup (ATP/WTA players) | about 40: + total games 189, player games 190/191, 1st set games 204, to win a set 192/193, total sets 314, set/game handicap, exact sets... | player games O/U, to win a set, 1st set games Over 8.5 / Under 10.5 / Under 12.5, total sets Under 2.5 |
| WTA / WTA 125K | off-season (none listed today) | – |

## Settlement rules (read from sportybet.com/ng/help?nav=sports, the copy saved 20 Dec 2026, no login)
- "In case of default, retirement or walkover of any player, all undecided bets are considered void."
- "If a player retires all undecided markets are considered void."
- "If a match tie-break is played as a deciding set in Best of 3 format, it will be considered as the 3rd set."
- "Every tie-break or Match tie-break counts as 1 game." A tiebreak counts as a game in total games.
- Delays (rain and so on): markets stay unsettled until the match continues.

How the backtest applies these rules:
- Walkovers and cancellations are void.
- A retired match settles only legs already decided before the retirement: a completed 1st set, a player who
  already won a set, an Over line already passed, or total sets Over once a 3rd set started. Everything else is void.
- UTR plays a match tie-break as the 3rd set in about 5% of its 3-set matches (stored as 10-8 and so on).
  It counts as one game.

## Data and model
- **Data:** `tracking/tdata/sr_tennis.db`, from Sportradar (SportyBet's own settlement feed), 14 Dec 2025 to 21 Dec 2026.
  - 31,144 singles rows. 11,216 matches were scored, meaning both players had at least 5 earlier results and at
    least 3 earlier matches with serve stats.
  - Doubles are excluded.
  - Serve stats were still downloading. About 85% of matches had them.
- **Player ids:** SportyBet's `sr:competitor:N` equals the Sportradar player uid, so players are matched by id.
  The picker also checks that the surname matches.
- **Point model:** each player has a serve rating and a return rating.
  - Both are updated after every match from "Service Points Won", using earlier matches only.
  - Chance of winning a serve point = sigmoid(tour average + my serve − opponent's return).
  - An exact game → tie-break → set → best-of-3 calculation turns that into every market.
- **Elo:** an Elo on match results is added for the winner-type markets.
- **Calibration:** a logistic layer per tour and market, fitted on TRAIN only.
- **Time split:** TRAIN is the earliest 65% (to 26 Sep 2026). TEST is the latest 35% (26 Sep to 21 Dec 2026).
- **Leg counting:** one leg per match, market side and band.
- **Pass rule (project):** every band from the threshold up wins ≥ 82%, with n ≥ 200 per band (a small top band
  is pooled into the one below). TEST from the threshold up must also be ≥ 82% with n ≥ 100. Tier 2 uses the same
  rule at 78%.
- **Games markets are tiered per line.** The pooled family mixes easy lines (1st set Under 12.5 loses only on a
  tie-break) with hard ones (player games Under 8.5–12.5 win only 60–80% at "80%" model chance). So the picker
  uses each line's own result.

## Results: one-line markets (all legs / TEST)
| Tour | Market | Verdict | All | TEST |
|---|---|---|---|---|
| UTR Men | Winner | **Tier 1 from 0.80** | 863 legs 88.3% | 361 legs 88.9% |
| UTR Men | 1st set winner | **Tier 1 from 0.80** | 447 legs 87.0% | 184 legs 87.5% |
| UTR Men | Correct score 2:0 | Tier 2 from 0.75 | 301 legs 82.4% | 126 legs 79.4% |
| UTR Men | To win a set | **Tier 1 from 0.85** | 1,211 legs 92.5% | 527 legs 92.8% |
| UTR Men | Total sets Under 2.5 | Tier 1 from 0.80 (borderline) | 290 legs 84.1% | 108 legs 82.4% |
| UTR Women | Winner | **Tier 1 from 0.85** | 849 legs 91.4% | 375 legs 89.1% |
| UTR Women | 1st set winner | **Tier 1 from 0.85** | 617 legs 90.6% | 270 legs 88.5% |
| UTR Women | Correct score 2:0 | **Tier 1 from 0.85** | 290 legs 89.3% | 125 legs 87.2% |
| UTR Women | To win a set | **Tier 1 from 0.85** | 1,471 legs 91.1% | 628 legs 89.3% |
| UTR Women | Total sets Under 2.5 | **Tier 1 from 0.85** | 391 legs 89.5% | 170 legs 90.0% |
| WTA + WTA 125K | Winner | FAIL | 0.70: 75.6% (n 340); 0.80: 77.6% (n 85) | – |
| WTA + WTA 125K | 1st set winner, correct score, total sets | FAIL (too few 70%+ legs) | – | – |
| WTA + WTA 125K | To win a set | Tier 2 from 0.80 | 1,078 legs 82.7% | 206 legs 78.6% |

Below 0.80 the winner-type markets are overconfident. For example, UTR Men winner at 0.70–0.75 wins 68%. Only the
bands above pass.

## Results: games markets per line (only lines that pass are listed)
| Tour | Line | Verdict | All | TEST |
|---|---|---|---|---|
| UTR Men | 1st set Over 7.5 | Tier 1 from 0.85 (Tier 2 from 0.70) | 694 legs 87.2% | 343 legs 86.0% |
| UTR Men | 1st set Under 10.5 | Tier 1 from 0.85 (Tier 2 from 0.75) | 422 legs 86.0% | 162 legs 84.0% |
| UTR Men | 1st set Under 12.5 | Tier 1 from 0.80 | 3,640 legs 89.3% | 1,567 legs 90.3% |
| UTR Men | player games Over 9.5 / 11.5 | Tier 1 from 0.85 | 336 legs 84.8% / 1,140 legs 88.6% | 87.0% / 86.5% |
| UTR Men | player games Under 13.5 / 14.5 / 15.5 | Tier 1 from 0.80 / 0.70 / 0.80 | 87.0% / 84.2% / 88.5% | 87.1% / 85.6% / 88.2% |
| UTR Men | total games Under 26.5 / 27.5 | Tier 2 | 78.8% / 80.4% | 80.9% / 80.5% |
| UTR Women | 1st set Under 10.5 | Tier 1 from 0.80 | 2,097 legs 85.2% | 866 legs 87.0% |
| UTR Women | 1st set Under 12.5 | Tier 1 from 0.85 | 2,778 legs 91.9% | 1,109 legs 92.2% |
| UTR Women | 1st set Over 7.5 | Tier 2 from 0.70 | 79.3% | 79.1% |
| UTR Women | player games Over 9.5 / 11.5 | Tier 1 from 0.85 | 86.1% / 89.5% | 83.0% / 86.3% |
| UTR Women | player games Under 12.5–15.5 | Tier 1 from 0.75–0.80 | 83.5–90.7% | 85.7–90.2% |
| UTR Women | total games Under 27.5 | Tier 1 from 0.75 (other Under lines Tier 2) | 838 legs 82.2% | 313 legs 83.4% |
| WTA | 1st set Over 7.5 | **Tier 1 from 0.80** | 3,685 legs 84.9% | 881 legs 84.3% |
| WTA | 1st set Under 12.5 | **Tier 1 from 0.80** | 4,073 legs 88.9% | 945 legs 90.2% |
| WTA | player games Under 15.5 | **Tier 1 from 0.75** | 3,292 legs 86.0% | 793 legs 86.5% |
| WTA | 1st set Under 10.5, player games Under 13.5 / 14.5 | Tier 2 | 78.5% / 79.1% / 80.1% | 78.8% / 79.0% / 80.1% |

Failed lines:
- Every total games Over line.
- Every WTA total games line.
- WTA player games Over.
- Player games Under at low lines (7.5–12.5 for men).
- 1st set Over 8.5 and Under 9.5, in line with the earlier ATP/WTA finding.

SportyBet currently offers games markets only on ATP/WTA events, not on UTR. The UTR per-line passes matter only if
SportyBet adds those markets.

## Live picker (`tennis_utr_picks.py`)
A leg qualifies only if all of these hold:
- Its band passes for its tour and market. Games markets are checked per line.
- The price is ≥ 1.20.
- Model − SportyBet `probability` is between 0 and 0.15.

Other rules:
- United Cup women's singles use the WTA calibration but are capped at Tier 2, because no backtest covers them.
- Only one leg per match is kept.
- The picker writes `reports/extra_picks_tennis_{date}.json`.

**21 Dec 2026 run: 0 legs.**
- 54 events were in the window (today and tomorrow).
- Skipped:
  - 26 ITF events (no data).
  - 16 simulated-reality events.
  - 9 UTR events with too little history: new Loughborough and Hyogo players.
  - 18 legs where the model was below 70%.
- Only 3 UTR matches could be modelled, and none had a 70%+ leg.

A 14-day test run (2 Jan United Cup women included) produced 5 Tier 2 legs, all on 1st set total games. This shows
the WTA path works.

## Caveats
- Only 12 months of Sportradar history, and TEST is about 3 months. The WTA sample is the smallest. Rerun
  `tennis_utr_backtest.py` monthly as the data grows; the picker reads the new calibration automatically.
- This backtest has no SportyBet prices. It shows the model is calibrated, not that it beats SportyBet's prices.
  The 0–15 point rule is applied only live. The SportyBet price archive (since 20 Dec 2026) will allow a
  price-level check later.
- UTR Men total sets Under passes Tier 1 only just (TEST 82.4%, n 108).
- Run `python tennis_utr_picks.py --update` to refresh results first. The stats collector
  (`collect_sr_tennis.py`) was still running when this was written.
