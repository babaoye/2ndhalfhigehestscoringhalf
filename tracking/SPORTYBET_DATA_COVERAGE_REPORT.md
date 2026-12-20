# SportyBet Market Data Coverage & Collection Strategy Report

* **Date:** 2026-12-20
* **Source Census:** `tracking/SPORTYBET_MARKETS.md` (21 sports, live snapshot from `oddsportal_bt/sporty_census.py`)
* **Related Drift Audit:** `tracking/2026-12-20_DRIFT_REPORT.md` (its SPORTYBET_MARKETS.md items were fixed on 2026-12-20)

---

## 1. Critique First: What Is Wrong With "Collect Data for All Markets"

Before building more scrapers, four structural traps in `SPORTYBET_MARKETS.md` need to be called out directly:

1. **You do not need data for all 21 sports — half the census cannot produce Tier 1 legs.**
   * **Virtual / RNG sports** (`eBasketball`, `eSoccer`, `eTennis`, `vFootball` — 580 listed games, 14 "Tier 1 potential" markets) are simulated or console-driven. Historical team/player form does not carry across sessions. Collecting data for them is wasted work.
   * **Single 50/50 line markets (`Short = 0`)** cannot produce 82%+ legs priced at `1.20–1.45` regardless of how much data you collect. In Cricket (76 market types), 64 of 76 have `none` Tier 1 potential. In American Football (43 types), 35 have `none`.
   * **Basketball** already failed out of sample on totals and favourites; collecting more box scores does not fix sharp NBA/EuroLeague pricing.
2. **Flashscore does NOT solve every Football stat across 5 seasons.**
   * Auditing `oddsportal_bt/flashscore.db` (`n=500` sample per source) shows a sharp split between Flashscore's two backends:
     * **Historical seasons (`2022-23` through `2025-26`, `df_st`):** `500/500` have `corners`, `shots`, `shots_on_target`, `shots_blocked`, `throw_ins`, `offsides`, `saves`, and `fouls` in both **FT and 1H**. However, **`0/500`** have `goal_kicks`, `shots_outside_box`, `tackles`, or `hit_woodwork`.
     * **Current season (`2026-27`, `gql`):** `500/500` have all 14 stats in both **FT and 1H**, including `goal_kicks`, `shots_outside_box`, `tackles`, `hit_woodwork`, and `xg`.
   * **Consequence:** For **Goal Kicks** (IDs `900622–900624`, `HIGH` Tier 1 potential, 4.8 short lines/game), **Posts & Crossbars**, **Tackles**, and **Shots Outside Box**, Flashscore only gives you the **current 2026/27 season** — not 5 seasons. You cannot do multi-season walk-forward validation on those 4 stats from Flashscore alone unless you combine it with Sportradar `cache_sr` (5,093 matches already on disk) and start archiving daily.
3. **Player props look huge in `Short` count, but have hidden data and lineup costs.**
   * Football player props (`800291 Player Fouls`: 49.1 short/game, `800097 Player Fouls Won`: 36.7, `800292 Player Accurate Passes`: 21.4, `776 Player Shots`: 21.3, `778 Player Passes`: 20.3, `800109 Player Not to Score`: 15.8, `780 Player Tackles`: 11.3, `800297 Player Saves`: 7.4, `777 Player SOG`: 6.9) account for the largest untapped pool of `1.15–1.45` selections on SportyBet.
   * **Counter-argument / risk:** Player props require **per-player match logs + starting XI lineups + minutes played**, and SportyBet voids or reprices non-starters. None of our current collectors (`flashscore.db`, FootyStats CSVs, `op_backtest.db`) store per-player football match logs yet. Only **goalkeeper saves (`800297`)** can be proxied directly from team `saves` (because 1 goalkeeper plays 90 minutes in ~98% of matches).
4. **Settlement provider mismatch (Flashscore vs. Sportradar).**
   * SportyBet settles on **Sportradar**. For `shots` (including blocked), `throw_ins`, `offsides`, and `saves`, Flashscore's `df_st` / `gql` counts can differ from Sportradar by ±1 on borderline events. Before promoting any Flashscore-trained stat market to Tier 1, cross-check at least 100 overlapping matches between `oddsportal_bt/flashscore.db` and `oddsportal_bt/cache_sr/match_detailsextended_*.json` to measure systematic bias.

---

## 2. Complete Coverage Matrix Across All 21 Sports

### A. Solved or Mostly Solved With Data Already on Disk

| Sport | High-Potential Unwired Markets (`SPORTYBET_MARKETS.md`) | Data Already on Disk | What Is Still Missing |
|---|---|---|---|
| **Football — Goals, Halves, Cards, FT Corners, FT SOT** | `18`, `10`, `14`, `16`, `19/20`, `63/85`, `66/68/88/90`, `547/548/553`, `60110`, `60180` (Early Goals), `138/139/151/152`, `900304–900307`, `900312` | `tracking/footystats/csv/` (110 files, 35,224 matches, 22 leagues × 5 seasons, with `home/away_team_goal_timings`, `1H/2H cards`, `referee`, `xG`) + `tracking/fdata/` | Backtest `60180 Early Goals` (using `home/away_team_goal_timings`), `xG` filter, referee card effect, and new leagues from the 110 CSVs. |
| **Football — 1H Corners, 1H/FT Shots (incl. blocked), Throw-ins, Offsides, Saves** | `900302/900303`, `177`, `900394`, `900552/900553`, `800287`, `900396`, `900568/900569`, `900580`, `900674/900675`, `900769`, `900609`, `900669`, `800297` (GK Saves proxy), `800829` (Each GK 1+ Save Each Half) | `oddsportal_bt/flashscore.db` (**running overnight** across all 22 Batch 1 + Batch 2 leagues × 5 seasons; `df_st` has 100% coverage of all these in FT + 1H) | Wait for overnight `collect-all` to finish; treat missing `yellow_cards` in `df_st` as `0`; verify Flashscore vs. Sportradar bias on 100 overlapping matches. |
| **Ice Hockey — Player Props & Period/Handicap Markets** | `777` Player SOG (`4.0` short/game), `768` Player Points (`2.0`), `719` Player Saves (`1.0`), plus already-tested `10` DC, `14/410` AH +1.5, `446` Period O/U | `tracking/nhl/nhl_boxscores.db` (**3,936 games**, `2023/24–2025/26`, full skaters + goalies + period scores) + `oddsportal_bt/op_backtest.db` | Build walk-forward backtests on `nhl_boxscores.db` for Player SOG, Player Points, Goalie Saves; wire already-passed `DC 1X`, `AH +1.5`, `Period O0.5`. |
| **Cricket — Per-Over Dismissals, Over-Range Totals, Milestones** | `641/642` Over Dismissal (`1.9–2.2` short), `1229/1230` Overs X–Y Total (`1.9–2.0`), `700/701` Any Player to Score 50 (`1.4`), `662` Player Runs Ladder (`6.1`), `1131` Both Teams Score X (`1.6`, wired) | `tracking/cricket/zips/` (**12,804 full ball-by-ball JSON matches** already downloaded) + `tracking/cricket/cricket.db` (innings + batters tables) | Add an `overs` table extraction pass from the local `tracking/cricket/zips/` (no re-download needed) to test `1229/1230` overs X–Y totals and `662` batter run ladders. |
| **American Football (NFL)** | `219` Winner, `1` 1X2, `64` 1H DNB, `916/920` Player Receptions/Yards, `1235` Player Touchdowns | `tracking/nfl/` (`games.csv` + `player_stats_2019..2024.csv`) | Pull `2025` season once nflverse publishes it (or from `pbp_2025.csv`), then run walk-forward backtest on receptions/yards/TDs. Note: low game volume (~16/week) and sharp lines. |
| **Tennis** | `204` 1st Set Total Games (`2.0` short), `850/851` Win Exactly 1 Set (`0.8–1.0`), `192/193` Win a Set, `188` Set Handicap, `1211` Match to End 2:0/2:1 (`1.2`) | `tracking/tdata/` (ATP/WTA 2016–2026 + TennisMyLife serve stats) | No new data needed. Wire already-passed `fav to win a set`, `fav wins 1st set`, `1st set O7.5`; test `set/game handicaps` and `1211`. |
| **Volleyball, Handball, Rugby** | Volleyball `314` Total Sets (`1.4` short), `525/526` Will There Be a 4th/5th Set (`0.7–0.8`), `850–853` Win Set; Rugby `14/16/66` Handicaps (`1.3–2.3`), `18/68` O/U (`1.0–2.0`) | `oddsportal_bt/op_backtest.db` (**8,745 new matches**: 3,872 Volleyball, 3,802 Handball, 1,071 Rugby Union) | Form-only walk-forward backtests (do **not** rely on OddsPortal closing prices for Volleyball since they contain in-play contamination). |

---

### B. Genuine Remaining Data Gaps (Ordered by Tier 1 Payoff)

| Priority | Gap / Sport | High-Potential Markets (`Short` / game) | Why Current Data Does Not Cover It | Free Source & Concrete Action |
|---|---|---|---|---|
| **1 (Highest)** | **Football: Goal Kicks, Tackles, Woodwork, Shots Outside Box (Multi-Season)** | `900622–900624` Goal Kicks (`2.7–4.8` short/game!), `900619/900756` Woodwork (`1.0`), `800054` Shots Outside Box (`0.8`) | Flashscore `df_st` (`2022–26`) returns `0/500` for these 4 stats; only `2026/27` (`gql`) has them. | **1)** Extract `121` Goal Kicks from the **5,093** `oddsportal_bt/cache_sr/match_detailsextended_*.json` files already on disk. **2)** Build a lightweight daily Sportradar archiver (`match_timeline/{mid}` + `match_detailsextended/{mid}`) + combine with Flashscore `2026/27` `gql` rows. |
| **2 (High)** | **Darts (PDC / Tour)** | `384` Total 180s (`3.8` short/game), `385/386` Home/Away 180s (`2.5` each), `372` 1st Set Total Legs (`1.0`), `314` Total Sets (`0.8`) — **100% coverage** on darts matches! | Zero darts data on disk. | Build `oddsportal_bt/collect_darts.py`: check **Flashscore Darts** (`sportId=14`, `df_st_14_{mid}` / `pq_graphql`) first (same client pattern, 180s + highest checkout + leg scores), with `dartsdatabase.co.uk` as fallback. |
| **3 (Medium)** | **Table Tennis** | `247` 1st Game Total Points (`2.0` short), `900111` Extra Points 1st Game (`1.0`), `246` 1st Game Point Handicap (`1.0`) — 120 games/day! | Zero table tennis data on disk. | **Warning first:** Many daily TT matches are short Czech/Russian Liga Pro sets with sharp variance. Test on **Flashscore Table Tennis** (results + per-game point scores) for 1–2 top tours before scaling. |
| **4 (Medium — High Effort)** | **Football Player Props** | `800291` Player Fouls (`49.1`), `800097` Fouls Won (`36.7`), `800292` Accurate Passes (`21.4`), `776` Player Shots (`21.3`), `778` Passes (`20.3`), `780` Tackles (`11.3`), `777` Player SOG (`6.9`) | Neither FootyStats CSVs nor `flashscore.db` store per-player match stats or starting XIs. | Two free sources if you decide to pursue player props: **1)** **FBref / Understat** (top 5–6 leagues player match logs: shots, SOT, fouls, tackles, passes, minutes), **2)** **Flashscore `pq_graphql` player-stats / lineups** (`2026/27` only). Note: `800297 Player Saves` (`7.4` short/game) does **not** need player logs — test it directly using team `saves` from `flashscore.db`. |
| **5 (Low)** | **Football Incident Markets** (`900987` Penalty Awarded, `900538` 1H Substitutions, `900606` Goal by Sub, `164/175` Last Corner) | `900538` 1H Subs (`1.0` short), `900987` Penalty (`1.0`), `900606` Sub Goal (`0.7`) | Team totals do not include event-level incidents. | Flashscore `df_sui_1_{mid}` (already verified HTTP 200) contains goals, penalties, and substitutions with exact minutes for all 5 seasons — can be added to `flashscore_client.py` for top leagues if needed. |
| **Skip** | **Virtuals, Basketball, Baseball (off-season), Boxing/MMA/Snooker/Dota/Futsal** | Low volume (1–25 games), off-season, RNG, or already failed out of sample. | Not worth collector maintenance until Priorities 1–3 are exhausted. | Skip for now. |

---

## 3. Recommended Execution Order (After Overnight Flashscore Run Completes)

1. **Test what is already on disk first (zero new scraping needed):**
   * **Hockey Player Props (B4):** Run walk-forward calibration on `tracking/nhl/nhl_boxscores.db` (`Player SOG`, `Player Points`, `Goalie Saves`).
   * **Football 1H Corners, Shots (incl. blocked), Throw-ins, Offsides, Saves, GK Saves Proxy:** Run walk-forward calibration on `oddsportal_bt/flashscore.db` (`2022–25` fit → `2025/26` & `2026/27` out-of-sample) + 100-match cross-check vs. `cache_sr`.
   * **Football FootyStats 110 CSVs:** Run the 7 tests from `DOWNLOAD_LIST.md` (1H team bookings, 1H match bookings, full-match cards in new leagues, SOT, fouls, corners, referee effect, plus `60180 Early Goals` from goal timings).
   * **Volleyball / Handball / Rugby:** Run form-based walk-forward tests on the 8,745 new matches in `oddsportal_bt/op_backtest.db`.
   * **Cricket Over-by-Over:** Materialize `overs` from local `tracking/cricket/zips/` and test `1229/1230` (overs X–Y totals) and `662` (player run ladders).
2. **Build the next 2 highest-leverage free collectors:**
   * **Goal Kicks + Daily Sportradar Archiver** (`oddsportal_bt/sr_archiver.py`): harvest `121` Goal Kicks from the 5,093 existing `cache_sr` files + daily `match_timeline/{mid}` archiving.
   * **Darts Collector** (`oddsportal_bt/collect_darts.py`): test Flashscore Darts (`180s`, leg totals, checkouts) to unlock `384/385/386` (8.8 short lines/game across 100% of darts matches).
3. **Decide on Football Player Props only after Steps 1–2:** If `Player Saves` (from team saves) and NHL player props pass 82% out of sample, build a targeted top-6-league player match-log collector for `Player Shots`, `Player SOG`, `Player Passes`, and `Player Fouls`.
