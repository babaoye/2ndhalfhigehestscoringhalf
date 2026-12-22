# Ice hockey (non-NHL), baseball and rugby union: tested 21 Dec 2026

**Scripts:**
- `oddsportal_bt/hockeyplus_backtest.py` runs the backtest and writes `reports/hockeyplus_calib.json`.
  - Use `--verdict-only` to reprint the verdicts without re-running.
- `oddsportal_bt/extra_hockey_picks.py` is the live picker. It writes `reports/extra_picks_hockeyplus_{date}.json`, which `longshot.py` already reads through `extra_picks_*`.

**Data:** Flashscore history in `tracking/fs_sports/fs_sports.db`, seasons 2021/22–2026/27.
- Ice hockey: 75,046 games in 28 competitions. 31 rows were dropped because the periods did not add up.
- Baseball: 5,260 games (LMP, LVBP, LIDOM, ABL).
- Rugby union: 5,221 games in 10 competitions. 43 rows were dropped.

## 1. What SportyBet really offers (checked live on 21 Dec, plus the price archive for 20–21 Dec)
- **Ice hockey** (167 games, 27 competitions):
  - Prices of 1.20–1.45 show up in these markets:
    - double chance (1.21–1.36)
    - handicap including overtime +1.5 (about 1.36)
    - team totals: Over 0.5 at about 1.34, Under 4.5 at about 1.35
    - match total: Over 3.5 at 1.21, Under 6.5 at 1.44
    - total including overtime
    - Asian handicap +1.5
    - European handicap
    - GG Yes (1.15–1.24)
  - Team totals (19/20) and 1st-period totals (446) are listed in only some leagues.
- **Baseball:** SportyBet offers **only** three markets, all including extra innings:
  - 251 Winner
  - 258 Total: one line close to 50/50, priced about 1.76–1.95
  - 256 Handicap: ±1.5 only, priced about 1.56–2.25

  There are no team totals and no alternative lines. On 21 Dec no baseball is listed at all; it is not even in the sport list.
- **Rugby union:** markets on offer today:
  - full Asian-handicap ladders (16) and 1st-half Asian handicap (66)
  - European handicap (14)
  - 1X2, double chance, draw no bet
  - winning margin, HT/FT, race to 10

  Totals (18/19/20/68/69/70) appear on some games only, nearer kick-off; the archive has them. Rugby league (NRL, Super League) is listed too, but we have no data for it.

## 2. Settlement rules (read from the saved sportybet.com/ng/help?nav=sports page)
- **Ice hockey:**
  - Every market is regular time unless its name says otherwise.
  - "If a game is decided by a penalty shootout, one goal is added to the winning team's score and the game total ... applies to all markets, which includes overtime."
  - Because that sentence may also change regular-time markets, **the backtest counts a regular-time leg as won only if it wins both ways**: on the 60-minute score, and on that score with +1 goal for the shootout winner.
  - "incl. overtime and penalties" markets (412, 410, 406) use the final score: the overtime goal, or +1 for the shootout winner.
  - Period markets count that period only.
- **Baseball:**
  - The general rule says extra innings don't count unless stated, and settlement is after 9 innings (8½ if the home team leads).
  - All three markets SportyBet offers say "incl. extra innings", so they settle on the final score.
  - The "at least 8.5 innings" rule is written for player markets.
- **Rugby:**
  - Over/Under is "during the regular time".
  - The handicap counts extra time ("Extra time is taken into consideration"), so it uses the final score.
  - 1st-half markets count the 1st half.
- **Data checks:**
  - Hockey regular time equals the sum of the 3 periods.
  - Overtime and shootout games are level after 60 minutes and won by exactly 1, and the Flashscore final score already includes the +1 for a shootout.
  - 20.4% of games are level after 60 minutes, against 21.4% on OddsPortal.

## 3. Method
- **Model:** each team's last 10 games in the same competition (at least 6 needed), the league's average over its last 400 team-games, and the goal-difference gap. Inputs use only games played before the match.
  - The coefficients are fitted by least squares on TRAIN.
  - Hockey uses a Poisson model per team. It also uses each league's share of level games that go to a shootout, and the home share of overtime wins, both taken from TRAIN.
  - Rugby and baseball use normal distributions, with the spreads of team, total and margin residuals fitted per league on TRAIN.
- **Split:** TRAIN is the earliest 65% of games and TEST the latest 35%. The TEST periods start on these dates:
  - hockey: 2025-01-14
  - baseball: 2024-12-19
  - rugby: 2025-04-12
- **Legs scored:** every possible leg on a grid of lines where the model chance is 0.70–0.95. A live leg can't exceed 0.95, because the price must be at least 1.20 and our chance at most 15 points above SportyBet's.
  - Bands: 0.70, 0.75, 0.80, 0.85, 0.90 (meaning 0.90–0.95).
  - **n counts distinct games.**
- **Pass rule:**
  - Tier 1: every band from the threshold up, among bands with 200 or more games and no gaps, wins at least 82%, and the TEST games of those bands, pooled, number 100 or more and also win at least 82%. Tier 2 uses 78%.
  - A band with fewer than 200 games is not validated, and no leg is ever taken from it.
- **League cap:** each league's own record over the passing bands must be 82% or better on 100 or more games. A league under 100 games is capped at Tier 2; a league under 82% is capped at Tier 2 at best (78%+) and gets no tier below 78%.
- **NEW: price check.** The all-games test is not enough: the live rule picks the legs where our model is *above* SportyBet. So OddsPortal closing 1X2 prices were joined to the Flashscore games by league, date and score:
  - hockey: 21,947 games
  - rugby: 932 games

  The legs where our model was 0–15 points above the market (with the market at 0.80 or lower, like a leg at 1.20+) were then scored. For handicaps, the market's chance comes from the strength implied by the 1X2 price.

## 4. Results

### Ice hockey (75k games; regular time with the both-ways shootout rule)
| Market | Verdict (bands) | Real win rate, all / TEST | Price check (live-like legs) |
|---|---|---|---|
| Team total Under | **Tier 1 from 0.85** | 87.8% (58k games) / 87.7% (21k) | no O/U prices, not testable |
| Team total Over | **Tier 1 from 0.85** | 90.5% (88k) / 90.5% (31k) | not testable |
| Match total Over (= total incl. OT Over) | **Tier 1 from 0.80** | 86.1% / 85.6% (18k) | not testable |
| Match total Under (incl. OT the same) | **Tier 1 from 0.85** | 87.7% (10k) / 88.3% (4.2k) | not testable |
| 1st period total Over (0.5) / Under (2.5) | **Tier 1, 0.80–0.85 only** | 83.4% / 82.5%; 82.4% / 82.6% | not testable |
| GG Yes | **Tier 1 from 0.80** | 87.3% (70k) / 86.7% | priced 1.15–1.18, so almost never 1.20 |
| Double chance 1X / X2 / 12 | passes on all games (0.85+) | 88.5% / 89.9% / 83.1% | **FAIL: 75.8% / 55.3% / 78.2%** (n 219 / 38 / 18,057) |
| AH regular time + (+0.5 to +2.5) | passes on all games (0.85+) | 85.9% / 85.6% | **FAIL: 74.4%** (n 8,112; market 75.9%) |
| Handicap incl. OT +1.5 / +2.5 | passes on all games (0.85+) | 85.8% / 85.4% | **FAIL: 74.1%** (n 7,689) |
| 1X2 win (60 min), winner incl. OT | passes on all games (0.80+) | 86.3%, 85.9% | **FAIL: 71.1% (45), 78.5% (181)** |
| AH −, handicap incl. OT − | small samples | – | FAIL / too small |
| GG No | fail (never 70%+) | – | – |

**Main finding: on result and handicap markets, our form model has no edge.** When it sits 5–15 points above the price, the leg wins at about the *price's* chance, not ours. For example, the AH + group with a 5–15 point gap won 76.8% when the model said 86.9% and the market said 78.3%. So these markets are **never booked** (`NO_EDGE` in the picker), even though they pass on all games.

Totals can't be tested this way, because OddsPortal has no hockey O/U prices. They keep their tiers (the same standard as euhockey_calib), but they carry the same risk. The SportyBet price archive plus Sportradar results will allow this test after 2–3 months.

**Weak leagues** (capped by the picker):
- Match total Over: KHL 78%, VHL 80%, Czech 82%, Liiga 81% (all Tier 2 caps).
- 1st period Over: Czech 78% (fail), SDHL 75% (fail); KHL, MHL, VHL, Liiga and Belarus Tier 2.
- 1st period Under: MHL 76% (fail).
- GG Yes: SDHL 77% (fail); WHL, Auroraliiga and Belarus Tier 2.
- Match total Under from 0.85: most leagues have fewer than 100 games, so Tier 2. NHL 59% (22 games), DEL 74% and AHL 71% are weak.
- Team totals: no weak league.

**Same leagues as the OddsPortal test (euhockey), model 0.80+:**

| League | Team Under: OddsPortal / Flashscore |
|---|---|
| DEL | 83.5 / 85.0 |
| DEL2 | 83.8 / 84.6 |
| KHL | 87.6 / 87.1 |
| VHL | 88.4 / 87.8 |
| ICEHL | 85.8 / 85.1 |
| Czech | 86.5 / 86.6 |
| Liiga | 86.3 / 86.5 |
| Swiss League | 86.5 / 87.1 |
| Slovakia | 84.7 / 84.9 |
| Denmark | 84.7 / 85.7 |
| AHL | 81.0 / 82.0 |

Match Under agrees within about 3 points; AHL is 74.6 / 77.3 and Denmark 73 / 78. So two independent data sources give the same answer.

### Baseball (5.3k games)
- Totals and team totals pass on paper:
  - match Over: 0.80+ wins 90.2%, TEST 88.8%
  - match Under: 87.2%, TEST 85.1%
  - team Under: 87.3%
  - team Over from 0.85: 91.6%
- **SportyBet offers none of these lines**, only one 50/50 main total and no team totals.
- The run line +1.5 fails: the 0.80 band has only 40 games, and 0.75 wins 76.9%.
- The winner never reaches a 70% model chance.
- **Verdict: no baseball legs are possible on SportyBet.**

### Rugby union (5.2k games, 10 competitions)
| Market | Verdict | Real win rate, all / TEST | Price check |
|---|---|---|---|
| Team total Over / Under | **Tier 1 from 0.80** | 88.9% / 87.9%; 87.9% / 86.7% | not testable |
| Match total Over / Under | **Tier 1 from 0.85** | 90.7% / 90.1%; 89.4% / 88.2% | not testable |
| 1H team Over / Under | Tier 1 from 0.85 / 0.80 | 89.7% / 88.5%; 87.8% / 86.9% | not testable |
| 1H match Over / Under | Tier 1 from 0.85 / 0.80 | 90.7% / 90.2%; 88.0% / 87.2% | not testable |
| AH + (full ladder) | passes on all games | 89.1% / 87.4% | **FAIL: 76.8%** (n 2,488; market 75.6%) |
| AH − | passes from 0.85 | 87.1% / 87.0% | **FAIL: 77.4%** (381) |
| 1H AH + | passes on all games | 88.5% / 87.1% | not testable; same kind as AH, so blocked |
| Double chance, 1X2 win | pass (about 1k games) | 86.8%, 87.8% | **FAIL: 78.7% (47), 78.0% (50)** |

No weak rugby league on totals. The earlier 803-match OddsPortal result for rugby totals is confirmed on 5.2k games. **Rugby handicaps, which are SportyBet's main rugby market, are blocked.**

## 5. Live picker (`python extra_hockey_picks.py`; `--debug` shows the matching and near misses; `--sport rugby --to DATE --no-save` previews later days)
- **Hockey:** non-NHL leagues with Flashscore history.
  - Markets 18/19/20/446 are scored only in leagues that euhockey/`HK_LG` does not cover: ECHL, MHL, Belarus, Alps, France, UK, Poland, Kazakhstan, Latvia, Erste Liga, OHL, U20 Sweden and the women's leagues. `sports_model.py` already covers the rest.
  - 412 and 29 are scored in every non-NHL league.
- **Rugby:** totals and 1st-half totals.
- **Baseball:** the code is ready, but SportyBet's lines can't qualify.
- **Not covered:** competitions without history (SHL, Swiss National League, Czech 1. Liga, Slovak 2nd league, U20, Spengler Cup, rugby league) are skipped.
- **Team matching:** a game must match exactly one Flashscore fixture within 3 hours, with both names similar. 3 of 83 hockey games were skipped today (VHL Molot v Bars, two Alps games). All 21 rugby union games matched in a preview up to 28 Dec.

**21 Dec run** (games up to 22 Dec):
- **Tier 1:** MHL, AKM-Junior v Stalnye Lisy (22 Dec 17:00): Stalnye Lisy team Under 4.5 @1.26. Model 89%, SportyBet 76%, backtest band 86.0%.
- **Tier 2:** MHL, Taifun v Amurskie Tigry: Amurskie Tigry Over 1.5 @1.23. Model 82%, SportyBet 78%, band 81.0%.
- **Tier 2:** MHL, Omskie Yastreby v Molot: Molot Over 0.5 @1.20. Model 82%, SportyBet 79%, band 81.0%.
- No rugby or baseball games fall in the window.
- GG Yes at Tier 1 strength was priced 1.15–1.18, below the floor.

## 6. Caveats and next steps
1. Totals have no price-conditioned test, and the handicap result above shows the gap rule can pick the model's mistakes. Track these legs separately in picks_log. After 2–3 months, re-test with `sporty_archive` prices plus `sr_results`.
2. Rows are scored on a grid of lines, so lines next to each other in the same game are correlated. n counts distinct games.
3. MHL is a junior league, and the Tier 1 leg today is MHL. Its league cell passes (100 or more games, 82% or better), but junior rosters change often.
4. The current form comes from `fs_sports.db` as last collected (20 Dec). Run `python collect_fs_sports.py collect --sport ice-hockey` (and rugby / baseball) first, so the picker has the latest results.
