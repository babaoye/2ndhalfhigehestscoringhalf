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
