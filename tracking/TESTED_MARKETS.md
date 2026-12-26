# Markets tested on 20 Dec 2026 (DATA_GAPS section A)

**How to rerun:** `python oddsportal_bt/gaps_backtest.py`. It writes:
- `reports/gaps_calib.json`: every type × model band × league
- `reports/gaps_backtest_out.txt`
- `reports/gaps_t1_rules.txt` and `reports/gaps_t1_rules.json`: the Tier 1 threshold for each type

**Data:**

| Sport | Source | Matches | TEST period |
|---|---|---|---|
| Football | football-data.co.uk | 53k | from 2025-07-01 |
| Football | FootyStats | 31.8k | from 2025-07-01 |
| Tennis | ATP and WTA files | 51k | from 2023 |
| European hockey | OddsPortal | 30k | from 2025-07-01 |

The TEST periods were never used to fit anything.

**Pass rule:**
- From the stated model chance upward, every band wins at least 82%.
- At least 200 games overall, and the TEST part alone wins at least 82%.
- League cells below 82% (n ≥ 150) are listed in `reports/gaps_backtest_out.txt` and must be capped at Tier 2.

**How each market gets its model chance:**
- **"market":** built from the bookmaker's own 1X2 and Over 2.5 prices, through a Poisson goal model split by half. This proves the win rate. It does **not** prove we beat SportyBet's price, and those legs will often be priced below our 1.20 floor.
- **"form":** our own team-form model (last 10 games). An edge against SportyBet is possible there.

## PASSED (can become Tier 1 once wired into live picking)

### Football, goal markets ("market" model; both datasets agree)
| Market | Tier 1 from model chance | Real win rate, all / TEST | Games |
|---|---|---|---|
| Asian Handicap home +1.5 | 80%+ | 90.4% / 89.9% | 42,646 |
| Asian Handicap away +1.5 | 80%+ | 88.2% / 88.3% | 25,909 |
| Double Chance 1X | 80%+ | 88.0% / 89.0% | 9,536 |
| Double Chance X2 | 80%+ | 88.3% / 88.6% | 2,858 |
| Double Chance 12 | 80%+ | 84.4% / 84.5% | 5,989 |
| Home win either half | 80%+ | 89.1% / 90.2% | 2,417 |
| Away win either half | 80%+ (FootyStats only; small) | 88.1% / 90.3% | 370 |
| Win to nil: No (home / away) | 80%+ | 86.9% / 88.4% | 17k / 36k |
| Team to score in both halves: No (home / away) | 80%+ | 84.5% / 85.6% | 12.6k / 30k |
| 2nd-half team Under 1.5 (home / away) | 80%+ | 85.4% / 87.9% | 31k / 44k |
| 2nd-half team Under 2.5 | 80%+ | 95–97% | 52k |
| 2nd-half match Over 0.5 | 80%+ | 84.1% / 84.5% | 12k |
| 2nd-half match Under 2.5 | 80%+ | 84.8% / 84.0% | 33k |
| Multigoals 0–4 | 80%+ | 88.0% / 88.1% | 47k |
| Multigoals 1–5 | 80%+ | 87.2% / 88.0% | 53k |
| Multigoals 1–6 | 85%+ | 90.7% / 91.3% | 53k |
| Team no goal in first 10 / 15 / 20 / 30 min | 80%+ (home 10 min: 85%+) | 83–90% | 0.6k–32k |

### Football, stat markets ("form" model, FootyStats, 22 leagues)
| Market | Tier 1 from model chance | Real win rate, all / TEST | Games |
|---|---|---|---|
| Total shots team Under | 80%+ | 90.5% / 86.1% | 195k |
| Total shots team Over | 85%+ | 90.1% / 90.9% | 60k |
| Total shots match Under | 80%+ | 90.0% / **82.9%** (TEST weaker: watch it) | 58k |
| Total shots match Over | 80%+ | 88.8% / 90.6% | 22k |
| 2nd-half bookings team Under | 80%+ | 90.9% / 90.7% | 98k |
| 2nd-half bookings team Over | 85%+ | 83.3% / 82.2% | 4.4k |
| 2nd-half bookings match Over / Under | 85%+ | 91.3% / 88.5% | 32k / 13k |
| Booking points team Under / Over | 80%+ | 90.6% / 89.4% | 84k / 52k |
| Booking points match Under | 80%+ | 88.8% / 88.9% | 47k |
| Booking points match Over | 85%+ | 86.3% / 86.7% | 9k |
| Most shots on target: home / away or draw | 80%+ | 86–88% | 0.6k–1.7k |
| Most shots / SOT / corners: home or draw | 85%+ | 87.6–88.9% | 1.8k–4.1k |
| Most shots 1X2 home, most corners 1X2 home | 85%+ | 89–90% | 0.6k–2.6k |
| Most shots / corners / fouls: away or draw | 80%+ | 83–86% | 0.3k–0.7k (small) |

### Hockey (regular time; form model, except Double Chance from odds)
| Market | Tier 1 from model chance | Real win rate, all / TEST | Games |
|---|---|---|---|
| Both teams to score (GG) | 80%+ | 85.8% / 85.7% | 27.6k |
| 2nd period Over 0.5 | 80%+ | 85.5% / 85.5% | 28k |
| 3rd period Over 0.5 | 80%+ | 86.7% / 86.9% | 29k |
| 1st period Over 0.5 | 85%+ | 88.1% / 88.4% | 0.7k |
| 1st period Under 2.5 | 85%+ | 85.0% / 87.4% | 0.5k |
| Asian Handicap home +1.5 | 85%+ | 85.0% / 84.5% | 7k |
| Asian Handicap away +1.5 | 90%+ | 83.9% / 83.1% | 0.8k |
| Double Chance 1X | 80%+ | 85.8% / 86.4% | 1.7k |

### Tennis (chance from the fair match price; ATP and WTA)
| Market | Tier 1 from model chance | Real win rate, all / TEST | Games |
|---|---|---|---|
| 1st set total games Over 7.5 | 80%+ | 87.7% / 87.8% | 48k |
| 1st set total games Under 12.5 (no tie-break) | 80%+ | 84.1% / 83.8% | 51k |
| 1st set total games Under 10.5 | 85%+ | 86.9% / 87.3% | 0.8k |
| Favourite wins the 1st set | 80%+ | 89.6% / 89.5% | 1.9k |
| Favourite to win a set, best of 3 | 85%+ | 88.8% / 89.1% | 21k |
| Favourite to win a set, best of 5 | 80%+ | 93.2% / 92.9% | 5k |

## FAILED (never Tier 1)
- **Football:**
  - GG / NG.
  - 2nd-half Over 0.5 for one team; 2nd-half match Over 1.5 and Under 1.5.
  - Both halves Over 0.5.
  - Multigoals 1–3, 1–4, 2–5, 2–6; multigoals 0–3 is mixed (passes on football-data, fails on FootyStats).
  - "No goal in the match in first 10/15/20 min": the match version is overconfident, while the team versions pass.
  - Most shots / SOT / corners / fouls for the away side outright; most fouls for the home side.
- **Hockey:** Double Chance X2; 2nd and 3rd period Under 2.5; period Over 1.5.
- **Tennis:** underdog to win a set (overconfident, 73–81%); total sets Under 2.5; 1st set games Over 8.5 and Under 9.5.

## Weak leagues (cap at Tier 2 even where the market passes)
The full list is in `oddsportal_bt/reports/gaps_backtest_out.txt` (172 cells). The main ones:
- **Hockey AH +1.5:** weak in nearly every Nordic, Swiss, German, Czech and Slovak league and in the AHL.
- **Hockey 1st period Over 0.5:** weak in the Czech league, Liiga, SHL, Allsvenskan, the Swiss league, KHL and VHL.
- **Football:** weak cells for 2nd-half bookings team Over (16 leagues), booking-points match Over/Under (12), 2nd-half match Over 0.5 (9) and 2nd-half match Under 2.5 (6).

## Live status (20 Dec 2026)

**Wired (football):** `oddsportal_bt/gap_picks.py` writes `reports/gap_picks_{date}.json`, and `longshot.py` reads it.

| Market | SportyBet market ID(s) |
|---|---|
| Double Chance | 10 |
| AH +1.5 | 16 |
| Win either half | 50 / 51 |
| Win to nil No | 33 / 34 |
| Team to score in both halves No | 56 / 57 |
| 2nd-half match Over/Under | 90 |
| 2nd-half team Over/Under | 91 / 92 |
| Multigoals 1–5 / 1–6 | 548 |
| Most shots on target home | 900318 |
| Most corners home | 162 |
| Booking points | 138 |
| Match cards 2nd half | 800065 |

Rules a leg must meet:
- Price 1.20 or more.
- Our chance 0–15 points above SportyBet's own chance.
- Leagues outside the 22 backtested ones are capped at Tier 2.

**Deliberately NOT wired:**
- **Total shots:** SportyBet's lines include blocked shots, but FootyStats and Sportradar counted shots on and off target only. The backtest measured a different statistic.
- **Early goals:** SportyBet's "Over/Under - Early Goals" is not the "team no goal in first X min" market we tested.
- **2nd-half team bookings:** SportyBet doesn't offer this market.

**Not wired yet:** the hockey and tennis passes (GG, period Over 0.5, 1st-set games, favourite to win a set).

**Run order for a scan:** `fb_stats_picks.py`, `fav_t1.py`, `sports_model.py scan hockey`, `tennis_model.py scan`, `gap_picks.py`, then `longshot.py 1e12 --tier=1`.

# Volleyball, handball, rugby union: tested 20 Dec 2026 (DATA_GAPS B8–B10)

**Script:** `oddsportal_bt/others_backtest.py`. Results join `reports/gaps_calib.json` and `reports/gaps_t1_rules.json`.

**Data (OddsPortal, 2024/25–2026/27, train = 2024/25, TEST = later):**

| Sport | Matches | Leagues |
|---|---|---|
| Volleyball | 3,072 | 8 |
| Handball | 3,393 | 7 |
| Rugby union | 803 | 4 |

**Models:**
- **Volleyball:** a per-set win chance taken from the fair match price, as in the tennis test.
- **Handball and rugby:** a team-form model fitted on 2024/25 only, plus Double Chance and favourites from the fair 1X2 price.

## PASSED
| Sport | Market | Tier 1 from model chance | Real win rate, all / TEST | Games |
|---|---|---|---|---|
| Handball | Team total Over / Under | 80%+ | 89.0% / 87.9% | 20.7k each |
| Handball | Match total Over | 80%+ | 89.0% / 89.3% | 10k |
| Handball | Match total Under | 85%+ | 90.3% / 90.1% | 6.8k |
| Handball | 1st-half total Over | 80%+ | 88.1% / 88.5% | 6k |
| Handball | 1st-half total Under | 85%+ | 91.2% / 91.1% | 3.4k |
| Handball | Handicap +1.5 to +7.5 (either side) | 80–85%+ | 89–96% | 0.4k–2.9k per line |
| Handball | Double Chance (from odds) | 80%+ | 91–92% | 0.3k / 0.6k |
| Handball | Favourite wins (from odds) | 80%+ | 92.1% / 92.1% | 432 |
| Rugby | Team total Over | 80%+ | 88.9% / 89.4% | 4k |
| Rugby | Team total Under | 85%+ | 86.6% / 85.2% | 2.5k |
| Rugby | Match total Over | 80%+ | 88.9% / 89.7% | 1.6k |
| Rugby | Match total Under | 85%+ | 84.7% / 82.6% (borderline) | 1.1k |
| Rugby | 1st-half total Over / Under | 85%+ | 89% | 803 |
| Rugby | Home handicap +3.5 to +20.5 | 80%+ | 90–96% | 0.3k–0.8k |
| Rugby | Double Chance home or draw (from odds) | 80%+ | 87.6% / 87.7% | 201 (small) |
| Volleyball | Favourite to win a set | 90%+ | 94.4% / 94.4% | 2.6k |
| Volleyball | Favourite wins the match (from odds) | 80%+ | 90.0% / 89.5% | 946 |
| Volleyball | Underdog to win a set | 85%+ | 85.8% / 85.0% | 409 |

## FAILED
- **Rugby:** the away handicap at every line (too few games), favourite wins, and Double Chance draw or away.
- **Volleyball:** 4+ sets, favourite −1.5 sets, favourite wins the 1st set, and no 5th set.

## Weak leagues (cap at Tier 2)
- **Handball:** Denmark, away +3.5.
- **Rugby:** Premiership team and match total Under; Champions Cup team total Under.

## UPDATE 20 Dec: handball is NOT wired, and the odds-based results above are unreliable
- **SportyBet offers only one near-50/50 line per handball market**, for example Over 57.5 at 1.86 and a +0.5 handicap at 1.85.
  - The 80%+ totals and handicap legs our model is honest on never appear at a playable price.
  - A Tier 1 leg would need us to disagree with SportyBet by about 30 points, and the 15-point cap rejects that as probable model error.
- **The OddsPortal closing prices for these sports look partly in-play.**
  - Favourites beat their "fair" chance by 5–7 points in every sport, against 1–3 points with clean tennis prices.
  - No opening prices were stored, so this can't be checked.
  - So the **odds-based rows above are NOT trusted**: Double Chance, favourites, and all volleyball set markets.
- **Odds-free check of handball favourites (form model):** at 80–90% they really won only about 80–81% (Tier 2). At 90%+ they won 97–98%, but SportyBet prices those at about 1.05–1.10, below the 1.20 floor.
- **Verdict:** handball, volleyball and rugby give no Tier 1 legs on SportyBet today. The form-model totals and handicaps are honest, but SportyBet doesn't offer lines where they're useful.

## Caveats
1. **We have no historical Over/Under or handicap prices for these sports, only 1X2 / winner.**
   - The total and handicap tests use lines spread around our own model's mean, so they prove the model's chances are honest across all games.
   - They can't show how the legs do on the games where SportyBet's line disagrees with us. Those are the games we would actually pick.
   - Expect the real rate on picked legs to sit a little below these numbers. The same caveat applies to football.
2. **Coverage is limited:**
   - Handball: 7 leagues (Poland, Hungary, Denmark, Germany, France, Champions League, Spain).
   - Volleyball: 8 leagues (Russia, Poland, Germany, France, Italy, Turkey, Japan, Brazil).
   - Rugby: 4 competitions (Top 14, Premiership, Champions Cup, Super Rugby).
   - Any other league is capped at Tier 2.
3. **Rugby is small:** 803 matches, about 280 of them in train. Treat its passes as provisional until more seasons are added.
4. **Not wired yet:** these markets aren't in live picking. That needs SportyBet market IDs for these sports and a live form feed.

# Cricket: tested 20 Dec 2026 (DATA_GAPS B6)

**Scripts:** `oddsportal_bt/cricket_backtest.py` (test) and `oddsportal_bt/cricket_picks.py` (live, read by `longshot.py`).

**Data:** Cricsheet, 12,522 matches. TEST = 2025 onward.

**Market choice:** only markets SportyBet prices short were tested, because 50/50 lines can't make Tier 1.

| Market | Result |
|---|---|
| T20 "1st innings over N – team dismissal: No" (SportyBet 1.22–1.30) | **FAIL**: really wins 75–81%, about what SportyBet's price implies |
| ODI "over N no dismissal" | PASS: about 87%. SportyBet mostly doesn't offer it, or prices it below 1.20 |
| ODI "1st innings any player to score 50: Yes" | PASS: 85% |
| T20 "Both teams to score X: Yes" (SportyBet 1131) | PASS on the model: 80%+ → 89.7% real (91.2% in TEST, 8,382 legs). By competition: IPL 92%, PSL 91%, BPL 90%, BBL 89%, CPL 87%, men's T20I 87% |

**Live reality (20 Dec):**
- Our model's run spread (±42, pooled across all T20 competitions) is too wide for the BBL. It said 40–52% where SportyBet implied 77–86%.
- What actually happened: both BBL teams reached 140 in about 65–80% of games across 2023–2026. SportyBet's 1.30 is about fair, with no edge and no Tier 1.
- **The IPL is where this market works:** both teams reached 140 in 86–90% of games in 2024–2026. Expect legs from March to May.
- `cricket_picks.py` correctly found 0 legs today. It's wired into `longshot.py` and will pick up IPL and PSL legs in season.

**Improvement to make before the IPL:** a separate run spread for each competition, instead of one pooled figure.


## Flashscore stat markets (tested 20 Dec 2026, `oddsportal_bt/fl_backtest.py` → `reports/fl_calib.json`)

**Data:** `oddsportal_bt/flashscore.db`, 31,986 games, the 22 FootyStats leagues, 2022/23 to now, team stats for the full game and the 1st half. TEST period: from 2025-07-01. The test replays the LIVE model (`fb_stats_picks.py` model2) on every game.

**Feed check** (`fl_sr_compare.py` → `reports/fl_sr_compare.json`): the same 1,558 games compared in Flashscore and in Sportradar, the feed SportyBet settles on.

| Stat | Same count | Within 1 | Mean diff (Sportradar − Flashscore) | Verdict |
|---|---|---|---|---|
| Corners, full game and 1H | 100% | 100% | 0.00 | Trusted |
| Offsides, full game | 85% | 97% | −0.11 | Trusted |
| Offsides, 1H | 92% | 99% | −0.06 | Trusted |
| SOT, 1H | 70% | 96% | 0.00 | Trusted |
| SOT, full game | 49% | 87% | −0.07 | Already validated on FootyStats |
| Throw-ins, full game | 28% | 61% | −1.13 | **Not trusted: capped at Tier 2** |
| Fouls, full game | 34% | 70% | −0.89 | Not used |

**Results: how often the model's 80%+ calls came in, overall (TEST in brackets):**

| Market | 0.80 band | 0.85 band | 0.90+ band | Verdict |
|---|---|---|---|---|
| 1H corners, team Over / Under | 83.7% (84) / 83.9% (84) | 88.7 / 87.1 | 92.9 / 92.7 | **PASS** |
| 1H corners, match Over / Under | 83.6% (83) / 83.1% (83) | 87.3 / – | – | **PASS** (5 leagues under 80% on match Under) |
| 1H SOT, team Over / Under | 82.7% (82) / 84.8% (84) | 88.2 / 87.3 | 93.8 / 92.6 | **PASS** |
| 1H SOT, match Over / Under | 82.7% (84) / 84.9% (84) | 89.6 / – | 92.4 / – | **PASS** |
| Offsides, team Under / match Under | 83.5% (83) / 83.0% (82) | 86.9 / 86.8 | 92.9 / 92.7 | **PASS** |
| Offsides, team Over / match Over | 78.9% / 81.3% | 85.1 / 85.7 | 90.1 / 91.3 | Pass from the 0.85 band only |
| 1H offsides, team Under | 83.6% (84) | 86.9 | 88.5 | **PASS**, but SportyBet has no 1H offsides market |
| 1H offsides Over, match Under | 69.9–81.9% | | | FAIL |
| Throw-ins (all) | 82.7–85.8% | 87.7–90.5 | 92–95 | Pass on Flashscore, but the feeds disagree: **Tier 2 max** |
| Full-game corners and SOT (cross-check) | 81.5–88.0% | 87–93 | 92–95 | Agrees with FootyStats. SOT team/match Over pass only from 0.85 |

**Wiring:**
- `longshot.py` `fl_tier()` uses the leg's band in `fl_calib`, capped by the league's own 80%+ record (150+ games). It covers market ids 177, 900302/3 (1H corners), 900550, 900654/5 (1H SOT), 900396, 900568/9 (offsides) and 900769, 900778/9, 900782 (throw-ins, Tier 2 max).
- `fb_stats_picks.py` now also writes `fb_stats_every_{date}.json`: every qualifying leg of a game, not just one per game. `longshot.py` reads it, so a game's best-tier leg is used. `--min-gap 0` applies the user's 0–15-point rule.
- Goal kicks, tackles, woodwork and shots outside the box are not tested: Flashscore has them for the current season only.


## NHL player props (tested 20 Dec 2026, `oddsportal_bt/nhl_props_backtest.py` → `reports/nhl_props_calib.json`)

**Data:** `tracking/nhl/nhl_boxscores.db`, NHL API box scores, 10,348 regular-season games from 2018/19 to 2026/27 so far. The download was checked against the real schedules: 1,271 / 1,082 (COVID) / 868 (56-game season) / 1,312 per season.
- **Fit:** the model was fitted on 2018/19–2024/25.
- **TEST:** 2025/26 plus 2026/27 so far, never used in fitting.

**Verified, not assumed:**
- Box-score shots on goal include overtime and exclude the shootout. This was checked shot by shot against the NHL play-by-play.
- SportyBet's rule: "If a goalie does not start the game, the bet will be voided." The test therefore counts only the goalie who started.
- SportyBet's rules say nothing about skaters who don't play. The picker therefore only takes skaters who played their team's last game.
- The outcome field `probability` is SportyBet's no-margin chance: it sums to 1.000 on 1X2 and totals. Props carry about 27% margin.

**Results (the pass rule, with the TEST games pooled from the threshold band up):**

| Market | Tier 1 from model band | Real win rate at 85–90% / 90%+ |
|---|---|---|
| Shots on goal 2+ | 0.85 | 85.9% of 5,626 / 90.8% of 2,056 (TEST 84.1% / 90.2%) |
| Goalie saves 16+ | 0.80 | 88.0% / 95.3% |
| Goalie saves 18+ | 0.85 | 88.2% / 92.9% |
| Goalie saves 20+ | 0.85 | 85.4% / 91.0% |
| Saves 22+, saves 24+, shots 3+ | none: Tier 2 at most | too few TEST games or too few games at 85%+ |
| Points 1+ | none | 187 games at 85%+ (under 200) |
| Assists 1+ | FAIL | the model is overconfident |

**Live (`nhl_props_picks.py`, first run 20 Dec):**
- 0 legs.
- Selections priced 1.20 or more get a model chance below 70% (93 of 107).
- The selections that would reach Tier 1 are priced 1.11–1.18, below the 1.20 floor.
- No goalie-saves markets were offered on the 9 games.
- The picker runs daily, so a Tier 1 leg is booked whenever one appears at 1.20 or more.

---

## Tests run 20 Dec 2026 (evening): darts, goal kicks, NFL, MoneyPuck xG, tennis serve stats

Full write-ups: `tracking/results_darts.md`, `results_goal_kicks.md`, `results_nfl.md`, `results_moneypuck_tennis_serve.md`.
Calibration: `oddsportal_bt/reports/darts_calib.json`, `gk_calib.json`, `nfl_calib.json`, `moneypuck_calib.json`, `tennis_serve_calib.json`.
**None of these is wired into the pick scripts yet.**

| Sport / market | Verdict | Key numbers | Practical use |
|---|---|---|---|
| Darts total 180s Over/Under (384) | **Tier 1** from model 0.80 | TEST 88.0% / 85.9% | Live today: 23 qualifying Unders at the World Championship |
| Darts player 180s Over/Under (385/386) | **Tier 1** from 0.80 (away Over from 0.85) | TEST 88–92% | World Championship caps: player Overs only from 0.85 (home) / 0.90 (away); total Under 0.85+ is Tier 2; from round 3 (best of 7+ sets) Unders are Tier 2 |
| Darts total sets, 1st-set legs, most 180s | FAIL | 78% or too few games | – |

**Darts WIRED (20 Dec 2026):** `oddsportal_bt/darts_picks.py` -> `reports/darts_picks_{date}.json`, read by `longshot.py`. Markets 384/385/386 and 1264 "No". Each leg's tier is the strictest of (1) the market's overall band incl. TEST, (2) the World Championship band for today's format (`wc_bands`; a cell with n < 200 caps at Tier 2), (3) model 0–15 pts above SportyBet's `probability`, price ≥ 1.20. Only PDC World Championship events are scored for now (sets format from market 532); other events are skipped until their format is wired. First live run: 11 Tier 1 + 5 Tier 2 legs, all Unders; 133 lines skipped for price < 1.20.
| Goal kicks Away Over 5.5, Home Under 10.5 | **Tier 1** from 0.80 | 85.1% / 86.9% (TEST 83.5% / 88.4%) | SportyBet lists goal kicks on about 4 big games a day; Tier 1 lines are priced 1.39+. Almost no legs |
| Goal kicks Away/Home Over 4.5, Home/Away Under 11.5, Match Under 20.5 | Tier 1 (when offered) | 85–91% | only one year of Sportradar data, TEST = 3 months |
| Goal kicks match Over 13.5, Under 18.5, 1st half | FAIL | 78–82% | – |
| NFL receptions Over 0.5 / Under 2.5, passing TDs Over 0.5 / Under 2.5 | Tier 1 on paper | 86–92% | SportyBet prices NFL props at one 50/50 line; 0 live legs qualify. Rule: listed players are runners (no void if a player doesn't play) |
| NFL passing TDs Under 1.5, anytime TD, team markets | FAIL | 72% / 61% / too few games | – |
| NHL team Under with MoneyPuck xG | Tier 1 from 0.80 (today's model: 0.85) | 6,540 legs 84.4%, TEST 84.2% | needs a daily MoneyPuck refresh in sports_model.py |
| Tennis player games Over with serve stats | Tier 1 (more legs) | 11,956 legs 86.8% (was 8,987 at 85.6%) | ATP/Challenger only; needs live serve stats |
| Tennis match games Over (with serve stats) | **new Tier 1** from 0.85 | 1,107 legs 88.1%, TEST 86.6% | mostly Over 18.5 |
| Tennis 1st set Over 8.5 (with serve stats) | **new Tier 1** from 0.80 | 2,663 legs 86.1%, TEST 85.0% | – |

To check: the MoneyPuck test found today's NHL team *Over* at 0.85+ also passes (84.2%, TEST 84.9%), but only team Under is listed as Tier 1.

---

## Tests run 21 Dec 2026: new sports from Flashscore / Sportradar data

Write-ups: `tracking/results_tennis_utr.md`, `results_minor_sports.md`, `results_court_sports.md`, `results_hockey_baseball_rugby.md`, `results_ncaaf.md`.
Live pickers write `oddsportal_bt/reports/extra_picks_<sport>_<date>.json`, which longshot.py reads (`--skip-extra=` leaves one out).

| Sport / market | Verdict | Key numbers | Live |
|---|---|---|---|
| UTR men winner / 1st set / to win a set | **Tier 1** from 0.80-0.85 | TEST 87.5-92.8% | `tennis_utr_picks.py`; few legs (new players lack history) |
| UTR women winner, 1st set, 2:0, sets Under 2.5 | **Tier 1** from 0.85 | TEST 87-90% | same |
| WTA 1st set Over 7.5 / Under 12.5, player games Under 15.5 | **Tier 1** | TEST 84-90% | off-season now |
| WTA winner, totals | FAIL | | |
| Snooker winner favourite | **Tier 1** from 0.85 | TEST 88.3% (814) | `minor_sports_picks.py` |
| Futsal 1X2 favourite (regular time) | **Tier 1** from 0.80 | TEST 91.7% (374) | 5 leagues only |
| Table tennis | FAIL / no edge (SportyBet prices game 1 exactly); Flashscore stopped Setka Cup data June 2024 | | – |
| Basketball (all markets) | **No edge**: legs the picker would take win at the bookmaker's rate (~78%, 36k games with real closing prices) | | Tier 2 at most |
| Volleyball, handball | pass on all games (88-93%) but price check underpowered: **capped Tier 2** | | `court_sports_picks.py` |
| Hockey (non-NHL) team / match totals, GG | **Tier 1** from 0.80-0.85 (league caps) | TEST 85.6-90.5% | `extra_hockey_picks.py` (leagues outside the existing scan) |
| Hockey handicaps, double chance, winner | **No edge**: selected legs win 74-78% (22k games with real closing prices) | | blocked (`NO_EDGE`) |
| Rugby union totals, 1st-half totals | **Tier 1** from 0.80-0.85 | TEST 86.7-90.1% | offered only on some games |
| Rugby handicaps, DC, 1X2 | **No edge** (76.8% vs market 75.6%) | | blocked |
| Baseball | totals pass on paper, but SportyBet offers no such lines; run line fails | | none |
| NCAA favourite (all FBS) | Tier 1 from 0.80 (TEST 90.9%); bowls alone FAIL; model = the market's spread, never above SportyBet | | `ncaaf_picks.py`, bowls Tier 2 |
| Darts 180s (from 20 Dec) | Tier 1 with World Championship caps | | `darts_live_picks.py` |

**Lesson:** a pass on all games is not enough for result/handicap markets. Check the legs the live rule would pick against real closing prices; on basketball, hockey and rugby handicaps they win only at the bookmaker's rate. Totals have no historical O/U prices yet; re-check with the SportyBet price archive in 2-3 months.

## 22 Dec 2026: football stat markets in 61 extra leagues (Flashscore)

`oddsportal_bt/fl_more_backtest.py` replays the live football stats model on 81,737 played games in the 61 leagues collected by `collect_fs_more_leagues.py` (2022 to now, 96% with stats). TEST = games from 1 Jul 2025. Results: `reports/fl_more_calib.json`, printout `reports/fl_more_backtest_out.txt`.

Tier 1 rule, stricter than for the 22 FootyStats leagues: the pooled band must pass (n ≥ 200, ≥ 82%, TEST ≥ 82%) **and** so must the league's own record in the same model zone (n ≥ 200, ≥ 82%, TEST ≥ 82%). For a SportyBet league split into groups (Italy Serie C, Spain Primera Federacion), every group must pass. This is enforced in `longshot.flm_tier()`.

| Result | Detail |
|---|---|
| Leagues with at least one league-proven market | all 61 (11 to 23 market types each) |
| Most common passes | team corners Under (FT and 1H), team goals Under, match goals Over (high model bands), team shots on target Under/Over |
| Weak pooled bands | team corners Over 0.80 band 81.4%, SOT Over 0.80 band ~81%, goals total Over 0.80 band 76% → only the higher model bands pass |
| Capped at Tier 2 | cards (Flashscore yellow + 2×red not yet checked against Sportradar booking points); Portugal Campeonato de Portugal (only group A collected) |
| Not tested | throw-ins (Flashscore vs Sportradar differ), goal kicks, fouls; Tunisia, Spain Segunda Federacion, Greece Gamma Ethniki, Italy Serie D (no stats on Flashscore) |

Data source note: Flashscore and Sportradar corners matched exactly on 1,558 games (`fl_sr_compare.py`); SOT and offsides are close but not identical.

## 22 Dec 2026: basketball favourites by bookmaker consensus (`oddsportal_bt/bk_consensus_picks.py`)

On 54,785 OddsPortal basketball games (moneyline incl. OT), the de-margined consensus chance is slightly too low for heavy favourites. Consensus 0.80-0.82 won 84.1% (TEST 83.2%, n=1,776), 0.82-0.84 won 87.4% (TEST 86.5%), 0.84-0.90 won 88-94%. Consensus 0.78-0.80 failed TEST (81.6%). Even at the best price across books, the return is about 0%, so the edge exists only where SportyBet pays above consensus.

**Live check, 22 Dec:** 90 games had a consensus, from The Odds API (NBA/NCAAB/Euroleague/NBL) and API-Basketball (same key, 100 calls/day). 10 had a Tier 1-strength favourite. SportyBet priced all of them below fair (for example, a fair price of 1.14 offered at 1.07), so **0 legs passed** price ≥ 1.20 and the value gate. For smaller leagues, API-Basketball usually has fewer than 3 bookmakers until near tip-off. Basketball raw price bands (median close): 1.20-1.25 won 80.1%, 1.25-1.30 won 75.9%. Every band is below 1/price.

## 22 Dec 2026: basketball alternative lines (`oddsportal_bt/bk_alt_bt.py` → `reports/bk_alt_calib.json`; live `bk_alt_picks.py`)

About 14k OddsPortal games, every .5 alt line priced at the close. The book's de-margined chance was compared with the real result (TEST = from 1 Jul 2025).
- **Tier 1-strength groups:** FT total Under at fair 0.78-0.84 won 82.5-88.1% (TEST 83.0-86.7%, n=739-3,133), the only group with a positive return at book prices 1.20-1.45 (+4-6%). Also FT total Over at 0.82-0.84 (86.6%), FT handicap home +pts at 0.82-0.84 (84.2%) and 1H Under at 0.80-0.82 (83.7%).
- **Fail:** Q1 totals, 1H handicaps and most bands below fair 0.80. Elsewhere the real rate is roughly equal to the book's fair chance.
- **Not in the data:** 2nd half, team totals, quarter team totals, player props.

**Live, 22 Dec:** 239 games and 2,700+ lines. SportyBet's short alt lines (1.18-1.23) carry a 4% margin, so the short side's fair chance is about 0.78-0.82. Those bands either fail TRAIN (handicap +pts 0.80-0.82 TRAIN 78.4%) or price below 1.20, and SportyBet offers few short-priced Under ladders. **0 legs.**

Caveat: SportyBet prices are mapped through OddsPortal-book calibration. Check this against the SportyBet price archive in 2-3 months.

**22 Dec, league split (from YOUTUBE_BASKETBALL_STRATEGIES_REPORT.md section 6).** Favourite minus-handicaps and FT Unders at book fair 0.70-0.84 were split by league. Alt lines exist only for NBA, Euroleague and ABA.
- NBA favourite −handicap: 79.2% (2023/24), 77.1% (2024/25), 83.5% (2025/26, n=544). Pooled about 79.6%, not stable → Tier 2 at most.
- NBA FT Under: 75-82% depending on the season. Euroleague FT Under: 77-81%. ABA: 73-75%.
- No league passes 82% in both periods. Softer European leagues have no alt-line history; test them with the SportyBet archive.

## 22 Dec 2026: ESPN BPI (Matchup Predictor) for basketball (`espn_bpi_collect.py`, `espn_bpi_bt.py`, live `espn_picks.py`)

Data: ESPN pre-game win chance for 13,339 finished games (NBA since Oct 2023: 4,397; NCAA men since Nov 2025: 8,942), free and with no login. Stored in `tracking/espn_bpi/`. 4,185 of them joined to OddsPortal closing moneylines.

Leakage check: ESPN Brier 0.1949 vs the market's 0.1897, so ESPN is slightly worse than the market. Its numbers are real pre-game values.

| Rule | Result |
|---|---|
| ESPN favourite 80-90%, any edge vs market | Wins at the market rate; return −1% to −6% |
| **ESPN ≥ 90% and ESPN ≥ market** | n=217: won 97.2% vs market 90.5%, return +1.9%. TRAIN (n=63) 95.2%, TEST (n=154) 98.1%. **Tier 1 quality, est 0.952** |

**Live, 22 Dec:** 50 NCAA games had an ESPN favourite ≥ 90%. SportyBet priced them at 1.01-1.06, even shorter than the market. The value gate (0.952 × price ≥ 1.02) needs ≥ 1.072, so **0 legs**. The best was Rice at 1.06 (value 1.009).

Other platforms checked 22 Dec:
- Forebet and Scores24 block automated access (403). Not used; the user was asked about headless access.
- Kalshi has open NCAA (188) and NBA (70) markets but no backtest yet. Polymarket had no basketball game markets.
- The rest are paid or football-only.

## 22 Dec 2026: basketball player milestones (points / rebounds / assists "X+")

- **NBA** (`si_collect.py`, `si_props_bt.py`, live `si_props_picks.py`): StatsInsider pre-game projected box scores vs real box scores, 2,507 games and 21,828 player-games (2022-2026). Projections are honest.
  - Tier 1: at milestone ≤ 70% of projection for 20+ point players (85-88%), and ≤ 55-60% for 12-20 point players.
  - SportyBet's lowest NBA milestone sits near the projection (hit 55-70%), so 0 NBA Tier 1 legs on 22 Dec.
- **Euroleague** (`euro_props.py`, official live.euroleague.net box scores, about 1,500 games E2022-E2026): projection = last-10 average. Tier 1 only at milestone ≤ about 50% of the average. 22 Dec: 1 Tier 1 leg (Tremont Waters 2+ assists @1.16, 88.5%).
- **Value legs** (hit rate × price ≥ 1.05) are common on Euroleague props: 22 of 70+ lines checked on 22 Dec.
  - **Caveat (not yet tested):** these are lines where SportyBet disagrees with a player's average. SportyBet may know about minutes or injuries. Track the GNGNLX-type value tickets before trusting them.
- SportyBet sells player props only for NBA and Euroleague.

## 22 Dec 2026: every SportyBet basketball half / quarter / team-total market (`bk_markets_bt.py`, live `bk_markets_picks.py`)

Data: op_backtest.db. 54,559 games have a closing moneyline and quarter scores; 14,333 also have a main total.
- Anchors: favourite chance (moneyline), main total and main handicap. Live, these come from SportyBet's own prices.
- Bands: favourite chance in 0.025 steps, line / expected in 0.02 steps. Backtests use the worse of TRAIN and TEST, with n ≥ 200 each.
- 2nd-half markets use the worse of the regular-time and incl.-OT versions.

Markets tested:
- **Results:** FT regular-time 1X2 and DNB, 1st/2nd half 1X2 and DNB, quarter 1X2, DNB and ±0.5 handicap, win both halves No, win all quarters No (team or any), HT/FT fav/fav.
- **Totals:** 2nd half total, quarter 1-4 totals, highest and lowest quarter O/U, team 1st-half totals, team 1st-quarter totals.

Most have Tier 1-level hit rates far from the line (for example, underdog win both halves No at fav 0.55+ wins 82-99%). The deciding factor is SportyBet's price.

**Live, 22 Dec:** 240 games → 1 Tier 1 leg passing the value gate: Bahcesehir 2nd Half DNB @1.16, real 89.8%.
- With 0.05-wide bands, 2 more legs passed (UCF 1X2, a CBA 2H leg). They were removed after the bands were narrowed to 0.025, because the band average flattered games at the bottom of a band.

Not tested:
- Odd/even (50/50 by design) and combination markets (1175-1178).
- Assists/rebounds 1X2 and player 3-pointers: still to do from the Euroleague box scores.
- Euroleague player 3-pointers (market 774): Tier 1-level only at milestone ≤ about 40% of the last-10 average (85-88%, small n). Near-average lines hit 50-65%. 0 legs on 22 Dec.
- Euroleague assists / rebounds 1X2 (900874/900877): 37-62% by team-average gap, unstable between TRAIN and TEST → no edge.

## 22 Dec 2026: all-sports sweep. Every SportyBet market that prices short (1.15–1.45), checked against our tests

How: `sporty_census.py` re-run on 22 Dec (`reports/sporty_census.json`; the 20 Dec copy is `sporty_census_2026-12-20.json`).
Every short-priced market in every sport was checked against this file and `results_*.md`. Already covered before today:
American football (`nfl_backtest --live`, `ncaaf`), ice hockey (hk_tier / hockeyplus), rugby, handball, snooker, tennis,
volleyball winner/set/total markets, darts 180s/sets/legs/170 checkout, basketball (all markets). Boxing / MMA / Dota:
winner-type only, no free history. The gaps found and tested today:

| Sport | Market (SportyBet id) | Result | Why |
|---|---|---|---|
| Football | Goal Bounds 450001-3, 810001; Excluded Number of Goals 450004-6, 810002; team/half Multigoals 549/550/552/553; team scores in both halves Yes 56/57; X-or-O/U 854-859; No draw & GG 900041; 1H or FT result 1179; Away No Bet 13; N goals in a row 60010-60021; lead by N at any time 60302-60307 | **Pass on accuracy, FAIL value gate** | `fb_more_bt.py` (85k matches, market-implied Poisson): honest, e.g. "away 3+ in a row: No" 0.825 band wins 84.0% (TEST 85.1%). But `fb_more_picks.py` on 6,251 live outcomes: SportyBet prices them AT the real rate, best est × price = 1.01. 0 legs. |
| Football | Early Goals 60180 | not tested | settlement rule unclear (Over 1.5 within "10" at 1.25 cannot be first-10-minutes goals) |
| Football | Penalty Awarded 900987 (No) | **FAIL** | Sportradar 12 months: No wins 69.5% Portugal, 71.7% Greece, 75.5% Serie A, 69.3% LaLiga (the leagues SportyBet lists it for). Watch: Championship 84.4%, Eredivisie 83.6% (one season only) |
| Cricket | Player to score 50: **No** (662) | **TIER 1 from model 0.825** | `cricket_more_bt.py`, Cricsheet 6,751 men's T20: player's 50+ rate over last 40 innings batted. 0.825 band 85.1% (TEST 85.7%), 0.85 86.5%, 0.90 89.5%; every competition 89–92% at 0.80+. Only innings the player batted are counted (SportyBet's help page does not say how "did not bat" settles). Live `cricket_more_picks.py`. Caveat: legs are where SportyBet rates the batter higher than we do; no SportyBet cricket price history yet to run the selection test |
| Cricket | Total ducks 695, 1st dismissal caught 816/817, team run outs Under 0.5 668/669, powerplay totals 1229/1230 (0-6/0-8/0-10 alt pairs) | **FAIL** | SportyBet prices at the real rate. BBL 2023+: ≥1 duck 69.9% (SB 1.42), 1st dismissal caught 71.1% (SB 1.40), no run out 66.9% (SB 1.35); powerplay alt lines never reach 82% |
| Volleyball | Team to win exactly 1 / 2 sets: **No** (850-853) | Pass from 0.85 (86.6–88.0%, TEST agrees) → **Tier 2 cap** like all volleyball | added to `court_sports_backtest.py` + `court_sports_picks.py`; 3 Tier 2 legs on 22 Dec |
| Table tennis | Extra points 1st game: No (900111) | **FAIL value gate** | real No 83.4% (167k matches, 82.9–84.1% every league) but SportyBet prices it 1.15 (78 of 83 games) → value 0.95 |
| Darts | Match winner favourite (186) | **FAIL** | model 0.80 band wins 78.0% (TEST 75.5%): overconfident |
| Darts | 1st set winner favourite (202) | **FAIL** (too few) | only 13 matches at 0.80+ with per-set data |
| Darts | Set 1 leg 1 winner (375), highest checkout (1246) | not tested | no throw-order data; highest checkout is a coin-flip line |

**Kalshi (22 Dec): the first calibration was INVALID.** The `previous_price` / `previous_yes_bid` fields saved by
`kalshi_collect.py` mean "24 h before the download", which for most settled markets is AFTER the game (0.72 'won' 98%).
Output kept as `reports/kalshi_*_INVALID_postgame_prices.*`. Fix: `kalshi_candles.py` downloads the real pre-game price
(last hourly candle ending at the start; start = occurrence_datetime − 3 h, verified on NBA, EPL, NHL games) into
`tracking/kalshi_pre/`; `kalshi_bt.py` now reads only that.

**Kalshi re-run on real pre-game prices (22 Dec, 655k prices, 21 Oct–22 Dec 2026, `reports/kalshi_calib.json`,
`oddsportal_bt/kalshi_bt_out.txt`):** Kalshi is **well calibrated everywhere** — basketball, NFL/NCAAF/soccer ("football"),
hockey, tennis; game lines and player props. Each 0.05 band wins within about ±1–2 points of its Kalshi price
(e.g. NBA spread 0.85–0.90 → 86.8% n=5,589; soccer/NFL total 0.85–0.90 → 87.1% n=3,642; NHL player points 0.85–0.90 →
88.5% n=1,824). Bands at Kalshi ≥ 0.85 meet Tier 1 strength (n ≥ 200, TEST ≥ 82%) in almost every family.
Meaning: **betting Kalshi favourites has no edge** (they win at their price), but a Kalshi price is a trustworthy
"true chance". A SportyBet leg would be value when Kalshi chance × SportyBet price ≥ 1.02. **Not yet proven:** the cases
where SportyBet and Kalshi disagree are exactly the ones we would book, and the all-markets calibration does not prove
Kalshi is right in those (the selection effect seen in basketball). Test that on the SportyBet price archive ×
kalshi_pre overlap once a few weeks have built up; until then any Kalshi-vs-SportyBet leg is capped at Tier 2.

**Booked 22 Dec:** combined Tier 1 **G5C9CG** (5 legs, odds 2.30, all-win chance 53.9%): Waters 2+ assists, Bahcesehir
2H DNB, Zhejiang 2H 1X2 Away @1.24 (82.4%), Stokes 50 No @1.22, Fraser-McGurk 50 No @1.14. It replaces UBDN6G.

**Kalshi live picker (`kalshi_picks.py`, 22 Dec):** maps Kalshi basketball winner/total/spread/team total, soccer
1X2/total/spread/BTTS/team total and NHL winner to SportyBet (only markets whose settlement rules were checked to
match). First run: 137 Kalshi games matched, 119 SportyBet legs at est >= 0.78, best value 1.019, so **0 legs**: SportyBet
prices these main lines at about Kalshi's chance. One leg (GSW-DAL handicap @1.19, value 1.033) passed on an earlier run
minutes before and then moved. Legs are TIER 2 only until the disagreement test passes.

## 26 Dec 2026: 'big odds' slips seen online (table tennis Under, darts no-180)

**Table tennis points markets at SportyBet's REAL prices** (`oddsportal_bt/tt_totals_bt.py`: 1,701 archived games
20-25 Dec, 1,568 settled from SportyBet's own gameScore, 15,256 outcomes). Every market returns < 1 per unit:
| Market | Result |
|---|---|
| Total points Under (the slip's 'Under 78.5 @1.77') | won 54.0% at avg @1.78 (needs 56.2%) -> return 0.96. Moldova Setka 67% (n=106, watch), Ukraine Setka 53.9% (n=553), Czech Setka 42.3% (n=104) |
| Total points Over | 46-45% -> 0.80-0.86 |
| Point handicap, 1st game totals/handicap, odd/even, player totals | 0.80-0.99 (1st-game handicap Away 0.3-0.4 band 1.015, n=309: noise level) |
Verdict: **no edge** in SportyBet table tennis points markets on 5 days of data. Re-run weekly as the archive grows
(about 300 TT games a day); test Moldova Setka Under and player-level tendencies when n >= 500.

**Darts MODUS 'first player to score a 180: None'** (slip prices 2.76-6.06 = 16-36% implied): MODUS 2020 (1,435
matches with 180s, Flashscore) had NO 180 in 9.5% of matches (16% in 4-leg matches, 7.6% in 7-9 legs). Flashscore has
no MODUS 180s from 2021 on; no free source found (Darts Orakel 403, Mastercaller / modusdarts.tv no MODUS stats).
Sportradar match stats DO carry '180 thrown' per player and per set (seen on PDC games in sportradar_results), so
when MODUS resumes in January the archive + sr_results saver collect its prices and (if Sportradar covers MODUS) its
180s automatically. Not testable until then; not bookable.

**Update 26 Dec (full data):**
- **Table tennis player model** (`oddsportal_bt/tt_model.py`): one year of SportyBet results (`sporty_results_collect.py 20`,
  399,151 matches 26 Dec 2025 - 25 Dec 2026, 4,625 players). Point-chance rating per player from earlier matches only,
  exact game/match score distribution. Raw model over-confident (says 84%, real 73%); with rating gap x0.6 it is calibrated
  within ~1-2 pts in the bands that hold >95% of matches. On 1,020 archived games at SportyBet's REAL prices (14,148
  outcomes) it still predicts WORSE than SportyBet (log loss 0.6787 vs 0.6732). Legs with model x price >= 1.02:
  n=1,479, return 0.940 +-0.050 (TEST 0.913) -> **NO EDGE**. Total points Under alone: too few value legs (<100) ->
  not enough data. Verdict: SportyBet prices Setka/TT Elite/Czech Liga Pro/TT Cup better than a public-results model.
- **MODUS darts 180s** (`modus_collect.py` from modussuperseries.com `match-db-stats.php`, 20,372 matches Sep 2022 -
  Dec 2026; `modus_180_model.py`): no 180 in 15.2% of matches (4 legs 25.3%, 7 legs 9.7%). Player 180-per-leg rate
  (decayed, shrunk) model is CALIBRATED on 14,611 rated matches: every band with n>=200 within 1.4 pts, TRAIN = TEST
  (no-180 bands 8.4% / 11.5% / 17.1% / 23.3% / 25.6%; fair prices 11.9 / 8.7 / 5.9 / 4.3 / 3.9). Total 180s Under 3.5 in
  model band 0.9-1.0: 94.0% (n=2,991, TEST 93.9%); Under 4.5: 95.4% (n=12,085). Slip @2.76 (36%) = almost never
  justified (model >30% only n=140, not enough data); @6.06 on a 20-25% match = value ~1.3-1.4.
  **Value not testable yet**: no SportyBet MODUS prices archived (MODUS resumes January). Re-test after ~2 weeks of
  archived MODUS prices; until then not bookable.

