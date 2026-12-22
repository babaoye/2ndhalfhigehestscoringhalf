# NCAA college football (FBS): favourites, backtest + live check (21 Dec 2026)

**Rerun:** `cd oddsportal_bt && python ncaaf_backtest.py` (about 2.5 minutes) → `reports/ncaaf_calib.json`, `reports/ncaaf_backtest_out.txt`.
**Live:** `python ncaaf_picks.py [--to YYYY-MM-DD]` → `reports/extra_picks_ncaaf_{date}.json` (today and tomorrow by default). It books nothing.

## Bottom line
- On paper, **"favourite wins" (Winner incl. OT) passes Tier 1 from model 0.80 over all FBS games.** The 1st-half DNB favourite also passes Tier 1 from 0.80, and the 1st-half 1X2 favourite from 0.85.
- **Bowls alone FAIL on sample size.** There are only 47 bowl/playoff games at model 0.80+ (they win about 83%), and TEST 2023–26 has just 20 of them, winning 75%. Every live bowl leg is therefore **capped at Tier 2**.
- **Can the model ever be 0–15 points above SportyBet's chance? Only trivially, and almost never at a usable price.**
  - The model is built from the closing spread, so it is the market's own opinion. Against the no-vig moneyline it sits within −0.7 to +3.3 points (5–95% range, median +1.4).
  - Live, against SportyBet's `probability` on 16 bowls, it ranged from −3.0 to +1.4 points.
  - The 1.20 price floor means SportyBet's chance must be at or below about 0.79–0.80. The model then lands at about 0.77–0.81, right on the Tier threshold.
  - Historically only 180 of 2,610 games at model 0.80+ (7%) had a market chance ≤ 0.80 and the model 0–15 points above it. Those won 83.9%.
  - **There is no edge here. These are "favourite at a fair price" legs.**
- **Today and tomorrow: 0 legs.**
  - Texas State −13.75 is the only favourite at model 0.80+ (0.829 v SportyBet 0.822), and its price is 1.16, below 1.20.
  - Georgia Southern @1.21 and Washington @1.26 have the model below SportyBet (0.767 v 0.786; 0.724 v 0.754).
  - Across all 35 listed bowls up to 3 Jan: 16 have a handicap ladder now, and none qualifies. The other 19 bowls have no 223 ladder yet. Rerun closer to kick-off.

## SportyBet (live, factsCenter, 21 Dec)
- **Tournaments:** "USA - NCAA Division I, FBS Post Season" (35 games, 21 Dec – 3 Jan) and the FCS National Championship (1 game). The FCS game is not covered and is skipped.
- **Markets per bowl:**
  - 219 Winner (incl. overtime): favourite 1.16–1.75 today.
  - 1 1X2 (regulation; the draw is about 4%).
  - 223 Handicap (incl. OT): a 5-line ladder, used as the live spread.
  - 225 Over/Under (incl. OT); 227/228 team totals.
  - 60 1st Half 1X2; 64 1st Half DNB; 66 1st Half Asian Handicap; 68 1st Half O/U.
  - 47 HT/FT; 83 2nd Half 1X2; odd/even.
- **Rules (SportyBet help page, American football section, saved copy `rules_sports_af.html`):**
  - "Markets do not consider overtime unless otherwise stated."
  - "Winner (incl. overtime): Which team will win the match? Overtime included."
  - 1X2 and DNB are regulation time.
  - Abandoned or postponed games are void unless they continue as stated.
  - A delayed game (rain, darkness) stays unsettled until it resumes.
  - College games cannot end tied (OT until there is a winner), so Winner incl. OT = the final result in the data.

## Data and method
- **Games:** CFBD schedules (`tracking/ncaaf/cfb_schedules`), FBS v FBS, 2015–2026. That gives **9,077 games with a closing spread, including 432 bowl/playoff games**.
- **Closing spread:**
  - CFBD consensus (`cfb_matchup_line`, regular season).
  - Otherwise the median over books in `cfbfastR-data/betting/cfb_line_odds.csv.gz`. Bowls come only from there; book abbreviations are mapped to home/away via `teams_colors_logos.csv` and the game description.
  - The two sources agree on the favourite in 98.9% of the 7,786 games that have both.
- **Elo:** CFBD pre-game Elo (`cfbfastR-data/schedules`). Bowls before 2023 have no Elo, so the Elo and combined models cover bowls from 2023 only.
- **1st half:** ESPN linescores, quarters 1+2.
- **Models, fitted on TRAIN 2015–2022 only:**
  - spread: logistic on the favourite's spread. P = sig(−0.028 + 0.1168 × spread).
  - elo: Elo difference + true home field.
  - comb: spread + Elo + home field.
  - 1st half: logistic on the full-game spread, for the HT lead (1X2) and for the lead with ties void (DNB).
- **TEST** = 2023–2026.
- **Market check:** the no-vig moneyline (median over books) stands in for SportyBet's `probability`.

## Results (pass rule: every band from the threshold up ≥ 82% with n ≥ 200; TEST pooled from the threshold n ≥ 100 and ≥ 82%; Tier 2 at 78%)
| Leg (all FBS games) | Verdict | 0.75 band | 0.80 | 0.85 | 0.90+ | TEST from threshold |
|---|---|---|---|---|---|---|
| **Winner incl. OT, favourite (spread model)** | **Tier 1 from 0.80** (Tier 2 from 0.75) | 78.2% (790) | 82.7% (946) | 88.7% (817) | 94.6% (1,579) | **90.9% (n=1,062)** |
| Winner, Elo model | Tier 1 from 0.85 (Tier 2 from 0.80) | 76.4% | 81.9% (1,248) | 89.6% (1,012) | 94.6% (758) | 91.3% (553) |
| Winner, spread + Elo | Tier 1 from 0.80 | 78.1% | 82.8% (921) | 88.4% (795) | 94.6% (1,591) | 91.0% (1,060) |
| **1st Half DNB, favourite** | **Tier 1 from 0.80** | 77.8% | 83.6% (758) | 85.9% (696) | 94.9% (757) | 88.9% (677) |
| 1st Half 1X2, favourite | Tier 1 from 0.85 (Tier 2 from 0.75) | 79.0% | 81.9% (573) | 85.9% (561) | 94.4% (479) | 91.2% (317) |

**Bowls/playoff only: every leg FAILS (sample size).**

| Bowls/playoff | 0.80 band | 0.85 band | 0.90+ band | TEST |
|---|---|---|---|---|
| Winner (spread model) | 81.5% (27) | 78.6% (14) | 100% (6) | 0.80+: 75.0% (20) |
| 1st Half DNB | 69% (13) | 100% (4) | – | 0.80+: 80% (10) |

Bowls are close games (few big favourites), have opt-outs, and are played at neutral sites. The overall result cannot be assumed for them, so the live picker caps bowl legs at Tier 2 and excludes them when the bowl cell is below 78%.

**Calibration:** the spread model matches the real win rate within 1 point in every band (0.80 band: model 82.6%, real 82.7%). The no-vig market itself is just as calibrated (0.80 band 83.3%, 0.85 band 90.4%, 0.90+ 95.0%).

## Model v market (the key question)
- The model minus the no-vig moneyline over 7,254 games: mean |gap| 1.8 points. At model 0.80+, the 5/25/50/75/95% points are −0.7 / +0.7 / +1.4 / +2.1 / +3.3.
- So "0–15 points above" is met about 86% of the time (2,242 of 2,610 at model 0.80+, win 88.9%). That is only because the model copies the spread and the spread-implied chance runs slightly above the moneyline-implied one. **It is not information SportyBet lacks.**
- **With the 1.20 price floor** (SportyBet's chance ≤ about 0.80), 180 games remain (7% of model-0.80+ games). Mean market chance 0.788, real win rate 83.9%. That just clears 82%, and it is a thin band.
- **Live on SportyBet (16 bowls with a ladder):** model − SportyBet on Winner ranged from −3.0 to +1.4 points. Only 1 game reached model 0.80, and it was priced 1.16.

## Caveats
- The live spread comes from SportyBet's own 223 ladder (the line where the home side's no-margin cover chance is 50%), so model and SportyBet share one input. An independent spread (ESPN/DraftKings in `espn_cfb_event_odds`) was not wired in.
- Pre-2023 bowls have no Elo, so the Elo and combined bowl cells hold 2023+ only.
- The 2020 (COVID) season is thinner.
- Not tested: 1 1X2 regulation (draw about 4%), Race to X, handicaps, totals.
