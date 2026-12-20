# Darts backtest: 180s, sets, legs, 170 checkout (20 Dec 2026)

**Rerun:** `cd oddsportal_bt && python darts_backtest.py --live`. It takes about 1.5 minutes and writes:
- `reports/darts_calib.json`: every market × side × band, broken down by competition and World Championship format, plus the live check
- `reports/darts_backtest_out.txt`: the printed tables

Nothing has been wired into the pick scripts or `TESTED_MARKETS.md` yet.

## What SportyBet offers right now (checked live on 20 Dec)
- **Only the PDC World Championship**: 28 matches, 36–42 markets each. Every match is first to 3 sets, sets are best of 5 legs, and the correct-score variant is `bestof:5`.
- SportyBet lists other PDC TV events at other times of the year. It listed no Players Championship and no MODUS today.
- Example, Littler v Sevada:
  - 384 Total 180s: 7 lines (4.5–10.5).
  - 385 home 180s: 2.5–8.5.
  - 386 away 180s: 0.5–6.5.
  - The short end of each ladder is priced 1.01–1.15.
  - 372 1st-set total legs: one line (3.5), priced about 1.7 / 2.0.
  - 381 Most 180s: favourite 1.08.
  - 1264 170 checkout "No": 1.09.
  - 1246 / 1248 highest checkout: about 1.8–1.9, or 1.12 for a big favourite.
- Each outcome's `probability` field (SportyBet's no-margin chance) was read and compared with the model (see the live check below).

## SportyBet's darts settlement rules (verified)
Source: https://www.sportybet.com/ng/help?nav=sports, read today with headless Chrome and a temporary profile, no login. The copy is saved in the session scratchpad as `rules_sports.html`.
- "In the case of a match not being finished all undecided markets are considered void."
  - So if a match is abandoned, an unfinished 180s Under is **void**.
  - An Over that has already been passed counts as decided, so it stands.
- **Total 180s:** "If the total number of 180s thrown in the match will be over or under the indicated spread." The count covers the whole match. Nothing is said about sets versus legs, so the market counts every 180 in every set, including the extra legs of a deciding set.
- **Competitor1/2 total 180s:** "how many 180s will player 1 score in the match."
- **xth set – total legs:** legs in that set. **Total sets:** sets over/under.
- Bullseye counts as a red checkout colour. SportyBet may void markets that stayed open with a wrong score.
- **Not stated:** which feed SportyBet settles on (probably Sportradar). The Flashscore 180 counts were checked against the press for one match: the 2024 WC final, Humphries 23 v Littler 13 180s, averages 103.67 / 101.13, an exact match.

## Data checks (Flashscore, `tracking/darts/darts_fs.db`)
- **67,800 matches, but 180s and averages exist for only 5,906.** The covered events:

  | Event | Matches with stats |
  |---|---|
  | World Championship | 922 |
  | Premier League | 869 |
  | Grand Slam | 567 |
  | Players Championship Finals | 567 |
  | Euro Championship | 278 |
  | Matchplay | 279 |
  | Grand Prix | 279 |
  | World Series Finals | 231 |
  | Masters | 199 |
  | UK Open | 175 |
  | US Masters | 105 |
  | MODUS (2020 only) | 1,435 |

- **Players Championship (33k matches) has no 180s or averages at all:** legs only. MODUS has stats only for 2020. Those matches feed only the leg-strength Elo.
- **A missing stat row means 0.** With that rule:
  - The per-set 180s and legs add up to the match totals in 100% of set-format matches.
  - Legs won equal the score in 100% of leg-format matches.
- **Flashscore's player ids are per match, so players are keyed by short name** ("Littler L.").
  - Clash: "Smith R." is both Ross and Raymond Smith. Those two live matches were skipped.
  - Debutants with no history (Man Lok Leung) were also skipped live.
- **Formats come from the scores:**
  - set format = per-set rows exist.
  - first-to target = the winner's score.
  - World Championship sets are first to 3 legs, and the deciding set must be won by 2 (sudden death at 5–5; seen in the data up to 6–5).
  - Grand Prix sets are first to 3 legs; Masters (set era) first to 2.
  - Premier League draws (6–6, old format) were left out.
  - Everything is compared like with like: results are split by competition and format (`setsFT3` = first to 3 sets, and so on).

## Model (pre-match; previous matches only)
1. **Leg Elo** over all 67.8k matches (including Players Championship legs). A leg's win chance comes from the Elo gap, scale fitted on TRAIN.
2. **Exact distribution of total legs, total sets and 1st-set legs** from that chance and the format.
3. **Each player's 180s per leg:**
   - Decayed history (0.97 per match), shrunk with 40 pseudo-legs toward an Elo-based prior.
   - Poisson GLM on TRAIN with the legs as offset.
   - Negative-binomial dispersion fitted on TRAIN: alpha ≈ 0, so the counts are Poisson once the legs are known.
4. **Match 180s** = the two players added together, mixed over the legs distribution.
5. **170 checkout** = a per-leg rate fitted on TRAIN, Poisson over the legs.
- **TRAIN / TEST:** TRAIN runs to 2023-03-03 (65%); TEST is the 2,045 matches after that.
- **Lines:** each match gets a 7-line x.5 ladder around its own median, like SportyBet's. Only the riskiest line inside each band is counted, so there is at most one selection per match per band.
- **Bias check:** expected and actual 180s per match agree overall (TEST 7.24 v 7.23; World Championship 9.13 v 9.13). Two exceptions:
  - The model expects about 1 leg too many at the World Championship (19.5 v 18.9).
  - It expects too many 180s at the Grand Prix (7.4 v 6.2; that event is double-in).

## Results (pass rule: every band from the threshold up ≥ 82% with n ≥ 200, and TEST pooled ≥ 82% with n ≥ 100)
| Market | Verdict | From model | All bands (win) | TEST from threshold |
|---|---|---|---|---|
| 384 Total 180s **Over** | **Tier 1** | 0.80 | 0.80: 82.5% (2,048), 0.85: 87.4%, 0.90: 93.3% | 88.0% (n=2,412) |
| 384 Total 180s **Under** | **Tier 1** | 0.80 | 0.80: 84.2% (2,628), 0.85: 88.6%, 0.90: 93.5% | 85.9% (n=1,931) |
| 385 home 180s Over | **Tier 1** | 0.80 | 83.1% / 87.1% / 94.2% | 89.8% (2,697) |
| 385 home 180s Under | **Tier 1** | 0.80 | 83.0% / 88.2% / 94.5% | 88.9% (3,229) |
| 386 away 180s Over | **Tier 1** | **0.85** (0.80 band 81.8%) | 86.8% / 92.4% | 91.5% (1,991) |
| 386 away 180s Under | **Tier 1** | 0.80 | 82.4% / 88.4% / 93.8% | 88.3% (3,363) |
| 385+386 pooled (a player's own 180s), Over / Under | **Tier 1** | 0.80 | Over 82.5% / 87.0% / 93.4%; Under 82.7% / 88.3% / 94.1% | 89.5% / 88.6% |
| 1264 170 checkout: **No** | **Tier 1** | 0.90 | 96.2% (5,811) | 95.0% (2,032) |
| Total legs Over (leg-format events) | Tier 1 | 0.85 (0.80 band 78.8%) | 86.3% / 92.7% | 88.4% (804) |
| Total legs Under | FAIL (too few at 0.85+; the 0.80 band wins 86.5%) | – | | |
| 314 Total sets Over / Under | **FAIL** | – | 0.85 band 78.2% | |
| 372 1st set total legs | **FAIL / not short-priced** | – | the model never reaches 0.80; 0.70 band 73.6% | |
| 381 Most 180s favourite | **FAIL** (too few at 0.80+) | – | 0.70–0.75 bands 69–71% | |
- The model is very well calibrated on the 180s markets: in every band the model chance is within about 1 point of the real win rate.
- 1246 / 1248 (highest checkout) were **not tested**. Their main lines are coin-flips (1.8–1.9), and only the favourite's "player with highest checkout" is short.

## The World Championship (the only event SportyBet lists now), alone
Rounds 1–2 are first to 3 sets (`setsFT3`), which is today's format. From round 3 the format is first to 4 or more (`setsFT4`).

| Market (WC, setsFT3) | 0.80 band | 0.85 band | 0.90 band | 0.80+ TEST |
|---|---|---|---|---|
| 384 total Over | **81.2%** (314) | 84.1% (271) | 87.3% (63) | 82.4% |
| 384 total Under | 85.2% (304) | **74.2% (31)** | – | 82.9% |
| 385+386 player Over | **77.5%** (417) | 84.8% (495) | 92.5% (1,180) | 87.2% |
| 386 away Over | **75.7%** (210) | 80.7% (207) | 90.2% (581) | 86.1% |
| 385+386 player Under | 84.7% (626) | 88.4% (785) | 93.6% (596) | 89.1% |
| 1264 170 No | – | – | 95.1% (638) | 93.7% |

**Weak spots:**
- **World Championship, player Overs:** over-confident at model 0.80–0.85, and away Over is weak up to 0.90. At the World Championship use player Overs only at 0.85+ (home) or 0.90+ (away).
- **World Championship, total 180s Over:** the 0.80 band wins 81.2%. Use it from 0.85.
- **World Championship, total 180s Under:** only 0.80–0.85 is proven. Above 0.85 there are only 31 cases (74%).
- **World Championship round 3 and later (`setsFT4`, best of 7+ sets):** the Unders are weak (player Under 79.6% at 0.80, 82.4% at 0.85; away Under 75.0% at 0.80; TEST 0.80+ 76.9%). Cap them at **Tier 2 / avoid**. That format starts around 27 Dec.
- **Other events below 82% at 0.80+:**

  | Event | Market | Win rate |
  |---|---|---|
  | Grand Slam | player Unders | 77–79% |
  | World Series Finals | player Unders | 78–81% |
  | Matchplay | player Unders | 80% |
  | Masters | player Unders | 67–82% |
  | UK Open | total Under | 79.8% |
  | Grand Prix | total Over | 77.4% |
  | European Championship, Premier League (first to 7), Matchplay, Players Championship Finals | total legs Over | 72–80% |

## Live check (SportyBet probability v model, 25 of 28 matches scored, 1,246 selections)
- **Mean gap between model and SportyBet:**

  | Market | Mean absolute gap |
  |---|---|
  | 384 | 6.6 pts |
  | 385 | 5.8 pts |
  | 386 | 4.8 pts |
  | 372 | 5.1 pts |
  | 314 | 5.7 pts |
  | 381 | 4.0 pts |
  | 1264 | 2.1 pts |

- **Direction:** SportyBet expects **more** 180s than we do. On the Over side the model is lower by 3.6 pts (384), 3.4 pts (385) and 1.3 pts (386). In this World Championship so far, the model already over-predicts (7.56 expected v 6.75 actual over 65 matches), which leans towards Unders. That rests on only 65 matches.
- **Selections at model 0.80+:** 228. Only **28 are priced ≥ 1.20**; most short lines are 1.01–1.15.
- **27 selections** are in a passed band, with the model 0–15 points above SportyBet and price ≥ 1.20.
- After the World Championship weak spots are removed, **23 remain, all Unders.** For example:
  - Doets v Scutt total Under 13.5 @ 1.33 (model 0.86 v SportyBet 0.72)
  - Anderson v Smith total Under 13.5 @ 1.29
  - Humphries v Brooks away Under 6.5 @ 1.24
  - Wattimena v Evans away Under 5.5 @ 1.24

  The full list is in `darts_calib.json → live.qualifying`. Total Unders with model 0.85+ (Doets 14.5 at 0.90, for example) have too little World Championship history: treat them as Tier 2.
- The 4 Over picks (Littler total Over 5.5, Bunting/Wenig away Over 1.5, van Gerwen home Over 2.5, Heta/Chisnall away Over 2.5) sit in the World Championship cells that fail. **Do not use them.**

## Caveats
- The format target is taken from the winner's score. That is known before the match from the round, but a retirement or a Matchplay "win by two" overrun makes it look different.
- Many selections come from the same match (home, away and total are correlated). The bands count one line per match per band, but a ticket should not stack several 180s legs from one match.
- The model's 7-line ladder is centred on its own median. SportyBet's ladder is centred on SportyBet's own median (about 0.5–1 line higher), so SportyBet's actual short lines differ a little.
- **Not backtested against SportyBet's real prices:** the price archive holds only 3–7 darts matches, and it does not store the `probability` field. Recheck once 2–3 months of archive exist.
- **1264 "No" passes, but its price is about 1.09:** it adds almost nothing to a ticket.
