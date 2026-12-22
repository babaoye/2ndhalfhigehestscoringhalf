# MoneyPuck xG (NHL) and TennisMyLife serve stats (tennis): do they improve our legs?

Tested 2026-12-20. Scripts: `oddsportal_bt/moneypuck_test.py` and `oddsportal_bt/tennis_serve_test.py`.
Results: `oddsportal_bt/reports/moneypuck_calib.json` and `oddsportal_bt/reports/tennis_serve_calib.json`.
Nothing is wired into the live pickers yet, and nothing was booked.

Pass rule used (the project rule): Tier 1 means every model band from a threshold upward wins at least 82% with at
least 200 legs per band, and the TEST part of those bands also wins at least 82% (at least 100 legs). Tier 2 is the
same at 78%. A top band with fewer than 200 legs is pooled into the band below it. It is never dropped.

## Short answer

| Dataset | Does it help? | By how much | New Tier 1? |
|---|---|---|---|
| MoneyPuck xG → NHL team goal totals | **Yes, modestly.** The model gets sharper and better calibrated. | Brier score for team totals 0.2000 → 0.1958 (about 2% better), the same in TEST. Team Under Tier 1 goes from 5,121 legs at 83.8% to **6,540 legs at 84.4%** (TEST 84.2%). | Team Under now qualifies from a model chance of **80%** (it was 85%). Match totals are still not Tier 1. |
| TennisMyLife serve/return stats → tennis games markets | **Yes.** Most of the gain is more qualifying legs at the same or better accuracy. | Player games Over at 80%+: 8,987 legs at 85.6% → **11,956 legs at 86.8%**. Match games Over at 85%+: **1,107 legs at 88.1%** (TEST 86.6%), where the old features only reached Tier 2. | **Match games Over (from 85%)** and **1st set games Over 8.5 (from 80%)** are new Tier 1 candidates (men only). |

SportyBet market check (live on 2026-12-20, plus `SPORTYBET_MARKETS.md`):
- **NHL:** there is no team or match shots market. The markets offered were 1X2, O/U, team O/U, period markets, GG, correct score, and player props 777 shots, 719 saves and 768 points. Player shots on goal are already backtested and live (nhl_props). So MoneyPuck's only use is sharpening the goal totals.
- **Tennis:** there are no aces, double-fault or break-point markets. Offered were winner, set winner, set handicap, total games (189), player total games (190/191), 1st set total games (204), correct score and similar. So the serve stats can only feed the games markets.

## Part A: MoneyPuck xG and NHL goal totals (regular time)

### Data checks, verified on the data
- MoneyPuck shot files have periods 1–3 plus overtime (period 4; 5+ appears only in playoffs). They have **no shootout attempts**.
- The join is NHL gameId = season × 1,000,000 + MoneyPuck game_id.
  - 14,086 of 14,088 NHL API games for 2015/16 to 2026/27 joined.
  - The home team matched on all 14,086 after mapping L.A/N.J/S.J/T.B to LAK/NJD/SJS/TBL.
- MoneyPuck regulation goals (periods 1–3) equal the NHL regular-time score in **13,951 of 14,086 games (99.0%)**.
  - The regular-time score is the final score, except in OT/SO games, where both teams get the lower final score.
  - In the other 135 games, MoneyPuck is missing a goal event, mostly in 2015/16. Their xG is not used, but the games still settle on the NHL score.
- **OT games:** MoneyPuck's goals over all periods equal the final score in 2,069 of 2,099.
- **SO games:** MoneyPuck's goals over all periods equal the final score minus the shootout goal in 1,060 of 1,066. This confirms that the shootout adds exactly 1 to the winner and that MoneyPuck leaves it out.
- **Settlement:** every leg settles on the NHL API regular-time score, the same way as `nhl_backtest.py` and SportyBet's regular-time rule.
- **Harness check:** the existing model, run through the new script, reproduces `reports/nhl_calib.json` exactly for 2021/22–2025/26.

### Models compared
All models use the previous 10 games, need at least 6, and use prior games only.

| Model | What it is |
|---|---|
| OLD | The live model (`reports/hockey_model.json`). |
| BASE | The same 3 features, refit on NHL 2015/16–2020/21. |
| XG | BASE plus team xG-for and opponent xG-against over the last 10 games, regulation only. |
| XG20 | The same, with xG averaged over the last 20 games. |

Time split:
- All refits use 2015/16–2020/21 only.
- Every model is judged on 2021/22–2026/27 so far, which no model was fitted on.
- TEST = 2025/26 + 2026/27 so far, the same TEST as nhl_props.
- The old nhl_backtest had no split of its own. Its model was fitted on Sportradar data, so it is out of sample here too.

### Team goals Under: real win rate by model band (TEST in brackets)

| Model | 0.70 | 0.75 | 0.80 | 0.85 | 0.90+ | Tier 1 |
|---|---|---|---|---|---|---|
| OLD | 70.6% (n 3,442) | 73.3% (3,656) | 78.7% (3,791) | 82.6% (3,202) | 85.8% (1,919) | from 85%: 5,121 legs, 83.8%, TEST 83.4% |
| XG | 71.1% | 76.1% | 81.2% (5,340) | 85.8% (2,576) | 89.7% (204) | from 85%: 2,780 legs, 86.1%, TEST 84.6% |
| **XG20** | 72.7% | 77.4% | **83.2% (4,438)** | 86.8% (1,928) | 89.7% (174) | **from 80%: 6,540 legs, 84.4%, TEST 84.2%** |

### Team goals Over

| Model | Tier 1 |
|---|---|
| OLD | from 85%: 2,343 legs, 84.2%, TEST 84.9% |
| XG | from 80%: 5,962 legs, 82.8%, TEST 83.4% |
| XG20 | from 85%: 1,770 legs, 87.0%, TEST 86.5% |

The OLD model's team Over at 85%+ also passes on these numbers. docs/memory/fd-calibration.md lists only team Under as Tier 1, so this is worth a look.

### Match totals (Over and Under)
No model reaches Tier 1, and none reaches a passing Tier 2.
- Match Under at 80%: OLD wins 77.7%, XG 80.0% (n 419), XG20 79.9% (n 229).
- The TEST samples for these are 97 and 41 legs, too small to judge.

### Sharpness (Brier of P(Under) over all lines; lower is better)

| Model | Team | Team TEST | Match | Match TEST |
|---|---|---|---|---|
| OLD | 0.2000 | 0.1996 | 0.2197 | 0.2185 |
| BASE | 0.1983 | 0.1971 | 0.2195 | 0.2187 |
| XG | 0.1965 | 0.1954 | 0.2177 | 0.2165 |
| XG20 | 0.1958 | 0.1946 | 0.2178 | 0.2160 |

### What this means
1. **xG makes the model sharper, and the gain is stable in TEST.** About half of the gain over OLD comes from refitting on NHL games (BASE). The other half comes from xG.
2. **Calibration improves.** The live model is overconfident: it says 80% and wins 78.7%. The xG models are slightly under-confident: XG20 says 80% and wins 83.2%. That is the safe direction.
3. **Best variant: XG20.** Team Under qualifies for Tier 1 from 80%, with 28% more Tier 1 legs and a higher win rate (84.4% against 83.8%).
4. **Caveats:**
   - Two xG variants were tried, so this is mild model selection. XG20 is better on Brier in both the early part and TEST.
   - The refits were fitted on a lower-scoring era (2015–21). They still calibrate well afterwards.
5. **To use it live:**
   - The current-season MoneyPuck shots file must be refreshed. MoneyPuck updates `shots_2026.zip` during the season.
   - sports_model.py needs the XG20 features. It is not wired.
   - Prices: team Under legs at 80–85% will often sit near or below the 1.20 floor, as with the other hockey legs.

## Part B: TennisMyLife serve stats and tennis games markets

### Data
- TennisMyLife ATP tour + Challenger, 2018–2026: 63,369 completed best-of-3 matches. Best of 5, retirements, walkovers and defaults are excluded.
- 97.9% of these matches have full serve stats.
- **Check:** the winner's holds + breaks (+ tiebreak sets won) equals games won in 99.5% of matches, so hold and break percentages are derived correctly.
- **Men only.** TennisMyLife has no WTA, so WTA legs stay on the existing tennis_calib.
- Matches are ordered by tournament date, then round, then match number, so features never see a later match from the same tournament.

### Models compared
Each player's last 15 matches are used, and at least 6 are needed.

| Model | Features |
|---|---|
| BASE | The existing tennis_model / tennis_backtest features: average games won, lost, total and difference. |
| SERVE | BASE plus hold %, break %, serve points won %, return points won %, ace rate, double-fault rate, and the gap in overall dominance. |

Both models use a linear mean plus empirical training residuals (the existing method). Both are fitted on 2018–2022 and judged on 2023–2026 (30,873 matches, out of sample). TEST = 2025–2026. The two models are compared on the same matches.

### Pass rule by kind (all lines pooled)

| Kind | BASE | SERVE |
|---|---|---|
| Player games Over | Tier 1 from 80%: 8,987 legs, 85.6% (TEST 85.7%) | **Tier 1 from 80%: 11,956 legs, 86.8% (TEST 86.7%)** |
| Player games Under | Tier 2 from 80%: 1,578 legs, 79.3% | Tier 2 from 80%: 2,495 legs, 80.3% |
| Match games Over | Tier 2 only: from 80%, 1,859 legs, 80.6% | **Tier 1 from 85%: 1,107 legs, 88.1% (TEST 86.6%)**; Tier 2 from 80%: 5,182 legs, 82.9% |
| Match games Under | none (almost no legs ≥ 70%) | none |
| 1st set games Over | Tier 1 from 85% | Tier 1 from 80% |
| 1st set games Under | Tier 1 from 80%: 82.4% | Tier 1 from 80%: 83.6% |

### By line: what a booked leg would actually rest on

| Line | BASE | SERVE |
|---|---|---|
| Player games Over 8.5 | 8,859 legs, 85.6% | **11,242 legs, 86.7%** (TEST 86.5%) |
| Player games Over 9.5 | Tier 1 from 75%: 9,931 legs, 82.2% | Tier 1 from 75%: 11,478 legs, 83.2% |
| Player games Over 10.5 | not Tier 1 | **Tier 1 from 75%: 729 legs, 85.5%** |
| Player games Over 11.5 | 459 legs, 87.4% | 1,370 legs, 83.9% |
| Match games Over 18.5 | Tier 2: 1,854 legs, 80.6% | **Tier 1 from 85%: 1,041 legs, 88.2%** (TEST 86.7%) |
| Match games Over 19.5 | none | **Tier 1 from 80%: 368 legs, 84.2%** (TEST 199 legs, 82.4%; a small sample) |
| 1st set Over 8.5 | 37 legs only | **Tier 1 from 80%: 2,663 legs, 86.1%** (TEST 85.0%). The base rate is 75.6%, so this is real selection. |
| 1st set Over 7.5 and Under 12.5 | pass | pass |

**Warning on 1st set Over 7.5 and Under 12.5:** these pass, but they are just base rates. 89.3% of all 1st sets have 8+ games and 82.3% have no tiebreak. The model selects almost every match, and SportyBet prices them very short (204 minimum price 1.01). The serve model improves Under 12.5 only slightly: 83.6% on 27k legs against a base rate of 82.3%.

### Sharpness (out of sample)
- Brier of P(Over) is lower with SERVE for every target:
  - player games: 0.2120 → 0.2115
  - match games: 0.2319 → 0.2308
  - 1st set: 0.1783 → 0.1772
- The mean absolute error of the expected games barely moves (match 4.97 → 4.95).
- So the gain is mainly in spotting the more extreme matches, such as big servers or one-sided returners. Average accuracy hardly changes.

### What this means
1. Serve stats **raise the number of Tier 1 player-games-Over legs by about a third**, with a slightly higher win rate (86.8% against 85.6%).
2. **Match games Over (from 85%)**, mostly Over 18.5, and **1st set Over 8.5 (from 80%)** become new Tier 1 candidates. Both are men only (ATP + Challenger) and both are backed by TEST.
3. Player games Under and match games Under stay Tier 2 or below.
4. Not tested here: "favourite wins the 1st set" and "favourite to win a set". Those are odds-based gap tests and were not part of this test.
5. **To use it live:** the picker needs each player's last-15 serve stats at booking time.
   - The TennisMyLife 2026 file covers only finished matches up to its last update.
   - Sportradar match stats would have to be checked as a live source.
   - Then tennis_model.py would need the SERVE features and the new calibration. It is not wired.

## Suggested follow-ups (not done: the brief said not to edit models, pickers or TESTED_MARKETS.md)
- Add XG20 to the live hockey model (sports_model.py / nhl path) with a daily MoneyPuck refresh, and use its band table for tiers.
- Add SERVE features to tennis_model.py for ATP and Challenger singles. Add match games Over and 1st set Over 8.5 as Tier 1 leg types for men only, after a live price check against the 1.20 floor.
- Record these results in TESTED_MARKETS.md and docs/memory/fd-calibration.md.
