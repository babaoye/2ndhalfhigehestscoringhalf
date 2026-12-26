# SportyBet markets we have not tested yet: the plan to grow Tier 1

Built 20 Dec 2026 from a live catalogue of SportyBet markets (`oddsportal_bt/reports/sporty_market_catalogue.json`,
4 sample events per sport). SportyBet currently offers:

| Sport | Upcoming events | Distinct markets seen | Tested by us |
|---|---|---|---|
| Football | 898 | 365 | about 40 market types (see TESTED_MARKETS.md) |
| Hockey | 155 | 35 | totals, periods, GG, handicap, double chance, favourites |
| Tennis | 92 | 56 | games, 1st set, to win a set, total sets, favourites |
| Basketball | 277 | 137 | totals, favourites: **failed** |
| American football | 63 | 239 | none |
| Cricket | 55 | 332 | none |
| Volleyball | 104 | 36 | none |
| Table tennis | 116 | 3 | none (winner only) |
| Handball | 45 | 20 | none |
| Darts | 32 | 31 | none |
| Rugby | 26 | 52 | none |
| Boxing / MMA | 26 / 12 | 3 | none (winner only) |

**The Tier 1 rule doesn't change for new markets.** A market type joins Tier 1 only after a backtest of at least 200 games
(ideally thousands) where it wins at least 82% on seasons held back from fitting. Anything less is Tier 2 or below.

---

## Where all the data goes

All paths are relative to the project folder `2ndhalfhigehestscoringhalf/`.

**Rules:**
- Every source gets its own folder under `tracking/`.
- Keep the files exactly as downloaded: original names, no editing, no renaming.
- Never put scripts inside a data folder.
- Anything you download by hand goes straight into its folder below. **Don't leave it in Downloads.**

### Already on disk

| Data | Folder / file | Filled by |
|---|---|---|
| football-data.co.uk CSVs (22 leagues, 2019–2026) | `tracking/fdata/` | script (curl) |
| FootyStats Match CSVs (22 leagues × 5 seasons) | `tracking/footystats/csv/` | you, by hand; checklist in `tracking/footystats/DOWNLOAD_LIST.md` |
| FootyStats EPL API JSON (free key) | `tracking/footystats/` | script |
| Tennis ATP and WTA xlsx (tennis-data.co.uk) | `tracking/tdata/` | script |
| Tennis Challenger CSVs (TennisMyLife) | `tracking/tdata/tml/` | script |
| OddsPortal results and odds: hockey, basketball, football | `oddsportal_bt/op_backtest.db` (one SQLite database) | `oddsportal_bt/collect.py` |
| Sportradar match stats (cache) | `oddsportal_bt/cache_sr/` | `fb_stats_picks.py`, `gap_picks.py` (automatic) |
| SportyBet market catalogue (first sample) | `oddsportal_bt/reports/sporty_market_catalogue.json` | script |
| **SportyBet market census**: every market by sport, with lines, short prices, data needed and our status | **`tracking/SPORTYBET_MARKETS.md`** (raw data in `oddsportal_bt/reports/sporty_census.json`) | `oddsportal_bt/sporty_census.py`, re-run monthly |
| **SportyBet price archive**: every market and price, a few hours before kick-off | **`tracking/sportybet_archive/YYYY-MM-DD/HHMM_<sport>.jsonl.gz`** | `oddsportal_bt/sporty_archive.py`, twice a day |
| Our own picks and results | `tracking/picks_log.csv` | `tracking/track.py` |
| Backtest results (calibration) | `oddsportal_bt/reports/*_calib.json` | the backtest scripts |

### New sources: where they go and status (checked 20 Dec 02:50)

| # | Data | Folder | Status |
|---|---|---|---|
| B1/B2 | **Flashscore** match stats: goal kicks, throw-ins, offsides, 1H/2H corners, shots, saves, xG | `oddsportal_bt/flashscore.db`, with the raw cache in `oddsportal_bt/cache_fs/` | **Done** for 22 leagues × 2022/23–2026/27 (every played game has stats, except 29 Turkey 2022/23 games awarded after the earthquake, which have none). Re-run `python flashscore_client.py collect-all --seasons current` to add this season's new games. Older seasons (2022/23–2025/26) have corners, shots incl. blocked, throw-ins, offsides, saves, fouls (FT + 1H) but **no** goal kicks, tackles, woodwork or shots outside the box; only 2026/27 has those. A missing yellow-card row means 0 cards. SportyBet settles on Sportradar: compare 100 games before trusting a Flashscore-trained market |
| B1 | Sportradar match timelines (backup source, last 12 months only) | `tracking/sportradar_results/` (daily, from 2026-12-20, `sr_results.py`) + `oddsportal_bt/cache_sr/` (5,093 `match_detailsextended` files already on disk, with goal kicks) | **Running daily**. **Backfill started 20 Dec 22:10** (`oddsportal_bt/collect_sr_history.py` → `tracking/sportradar_history/`): every finished match still inside Sportradar's ~12-month window, the 22 leagues first, then the other 120 SportyBet competitions; timeline + team stats per match. Matches before about mid-Dec 2025 are already gone |
| B3 | Understat xG and shots | `tracking/understat/` | **Blocked**: understat.com showed only a "We will come back soon" page on 20 Dec. `python oddsportal_bt/collect_free_gaps.py understat` checks whether it is back |
| B4 | NHL API boxscores and player stats, 2018/19–2026/27 | `tracking/nhl/` (`nhl_boxscores.db` + `cache_boxscores/`) | **Downloaded**: 10,348 games (checked 20 Dec 18:20). Player props **tested and wired** (`nhl_props_backtest.py`, `nhl_props_picks.py --update` adds new games; see TESTED_MARKETS.md) |
| B5 | MoneyPuck shot CSVs | `tracking/moneypuck/` (`shots_{YYYY}.zip` + `teams_{YYYY}.csv`, YYYY = season start year) | **Downloaded** 20 Dec: 2015/16 → 2026/27 (`collect_free_gaps.py moneypuck`; re-run to refresh the current season). Not tested |
| B6 | Cricsheet ball-by-ball (BBL, BPL, CPL, Hundred, IPL…) | `tracking/cricket/` (zips in `zips/`, parsed into `cricket.db`) | **Downloaded**: 12,804 matches, 25,586 innings (IPL, BBL, T20I, ODI, PSL, CPL, BPL, Hundred). Tested and wired (see TESTED_MARKETS.md). Only "both teams to score X" (T20) passes on SportyBet-priced markets, and it is mainly an IPL market |
| B7 | nflverse games and player stats 2019–2024 | `tracking/nfl/` | **Downloaded** (12 MB). 2025 weekly player stats saved as `stats_player_week_2025.csv` (nflverse's new release name; `collect_free_gaps.py nfl`) |
| B8 | OddsPortal volleyball | `oddsportal_bt/op_backtest.db` (sport = volleyball) | **Downloaded and tested**: 3,872 matches (see TESTED_MARKETS.md) |
| B9 | OddsPortal handball | `oddsportal_bt/op_backtest.db` (sport = handball) | **Downloaded and tested**: 3,802 matches (see TESTED_MARKETS.md) |
| B10 | OddsPortal rugby union | `oddsportal_bt/op_backtest.db` (sport = rugby-union) | **Downloaded and tested**: 1,071 matches, 4 competitions; the United Rugby Championship has no archive (see TESTED_MARKETS.md) |
| B11 | **Flashscore darts** stats per player, for the match and each set: average, 180s, 140+, 100+, checkouts, checkouts 100+, highest checkout, legs won | `tracking/darts/darts_fs.db` (raw JSON in `tracking/darts/cache_fs/`) | **Downloaded** 20 Dec: **67,800 matches** (TV majors 5,947 · Players Championship 33,343 · MODUS 28,510), all but 2 with at least legs won (`oddsportal_bt/collect_darts_fs.py`; re-run `collect --group tv|floor|modus` to add new events; it resumes and retries). PDC TV majors (11 events) + Players Championship floor events 1–34, editions 2017/18 → now, then MODUS Super Series 2020 → now (about 4,800 matches a year). Flashscore keeps no darts stats before 2017/18. Stats come from GraphQL `dts` with providerId=7, and players are matched by the feed's JA/JB ids. Targets SportyBet Total 180s (384), player total 180s (385/386), 1st set total legs (372). **Only about 5,900 matches have 180s, averages and checkouts** (TV majors 4,471 + MODUS 2020 1,435). Flashscore gives Players Championship and MODUS 2021–26 matches only legs won, so those feed leg-strength models only. Backtest: `oddsportal_bt/darts_backtest.py`, results in `tracking/results_darts.md`. |
| B12 | TennisMyLife serve stats | `tracking/tdata/tml/` | **Downloaded** 20 Dec: ATP main tour `{YYYY}.csv` 2018–2026 with aces, double faults and break points (`collect_free_gaps.py tml`). The Challenger files already had them. Not tested. **WTA added 20 Dec:** `{YYYY}_wta.csv` 2018–2026, ~2,600 matches a year, same serve-stat columns (`collect_free_gaps.py wta`; Jeff Sackmann's tennis_wta repo no longer exists) |
| B14 | **Baseball** inning-by-inning scores (runs, hits): MLB (28,139 games) + winter leagues (Mexico LMP 4,118, Venezuela LVBP 3,087, Dominican LIDOM 2,150, Australia ABL 1,379, Puerto Rico, Arizona Fall, Caribbean Series), 2015 → now | `tracking/baseball/` (`raw/{mlb,winter}_{season}.json` as downloaded + `games.csv`) | **Downloaded** 20 Dec: 41,373 games (`oddsportal_bt/collect_baseball.py`, MLB Stats API, free). Japan and Korea are not in that API. SportyBet showed only single 50/50 lines (winner, total, handicap) in the off-season census; check the lines again in MLB season. Not tested |
| B15 | **NCAA college football** (FBS + FCS) 2014 → 2026: schedules + final scores, quarter scores, team box, player box (pass/rush/rec yards, receptions, TDs), closing spread/total (open+close in `cfb_matchup_line`, multi-book odds 2006–2025 in `cfb_line_odds.csv.gz`), play-by-play | `tracking/ncaaf/{release_tag}/` + `tracking/ncaaf/cfbfastR-data/` (sportsdataverse GitHub, free, no key) | **Downloaded** 20 Dec except play-by-play (`oddsportal_bt/collect_ncaaf.py`; `refresh` re-gets 2026). ESPN files cover ~870–965 FBS-involved games a season incl. ~40–48 bowls/CFP; quarter scores sum to the final in 100% of games; 2026 regular season complete + 9 bowl/CFP games to 20 Dec. FCS-vs-FCS: final scores only (~640/season in `cfb_schedules`), quarter scores for just 20–46 a season. Play-by-play parquet (~120 MB a season) still downloading (slow line, resumable). SportyBet lists 35 bowls: winner, 1X2, main spread ±1 and total ±1 at ~1.85, team totals and 1st-half lines on a few games. Not tested |
| B16 | **Sportradar tennis: UTR Pro Tennis Tour (men + women), WTA, WTA 125K** results with set scores + serve stats (aces, DF, 1st/2nd serve pts, break points, service games, tiebreaks) | `tracking/tdata/sr_tennis.db` (raw stats JSON in `tracking/tdata/sr_tennis_cache/`) | **Downloaded 21 Dec**: 33,114 matches (UTR Men 13,624, UTR Women 10,766, WTA 5,211, WTA 125K 3,513), 14 Dec 2025 -> now (Sportradar keeps ~12 months). Set scores match the result in 27,978/27,978 finished matches; no duplicates. Serve stats downloading (`oddsportal_bt/collect_sr_tennis.py stats`, ~6.5 h from 07:11). Same feed SportyBet settles on. UTR is NOT on Flashscore. Re-run `collect_sr_tennis.py all` weekly so history keeps growing |

**Results always go to the same places:**
- Backtest results: `oddsportal_bt/reports/<name>_calib.json`
- Written summaries: `tracking/TESTED_MARKETS.md`

---

## A. Done on 20 Dec 2026: every market we could test from data on disk

Results are in **`tracking/TESTED_MARKETS.md`** (script `oddsportal_bt/gaps_backtest.py`).

Still open from this section:
- An xG filter on the goal legs (FootyStats `team_a_xg`). It sharpens existing legs rather than adding a new market.
- Tennis set and game handicaps.
- Hockey "period with most goals" and 1X2 & Over/Under combos.

---

## B. Data from FREE sources: needs a collector or download

| # | Sport and markets | Free source | Access | What's in it | Effort |
|---|---|---|---|---|---|
| B1 | **Football: goal kicks, throw-ins, offsides, 1st-half corners, 1H shots, saves, sending off, penalty awarded, last corner, corner range** | Sportradar gismo `match_timeline/{id}` (already used in `live_sr.py`) | No login | Every event with its minute, for the last ~12 months only | Build a collector now, plus a daily archiver so history keeps growing |
| B2 | Football: saves, tackles, posts and crossbars, shots outside the box, player shots, player fouls, player to be carded | Sportradar gismo `match_detailsextended` and lineups | No login | Team totals per match; player stats in top leagues | Medium |
| B3 | Football: xG and shot maps for the top 6 leagues | Understat.com | No login, JSON in the page | 2014 → now | Small (offered earlier) |
| B4 | **NHL: player shots on goal, player saves, player points and assists, period totals** | NHL official API `api-web.nhle.com` | No login | Every game and boxscore since the 1990s | Small to medium |
| B5 | NHL shot data, extra | MoneyPuck.com downloads | Free CSV | Shots and xG since 2008 | Small |
| B6 | **Cricket: team innings total, total fours and sixes, extras, run outs, top batter/bowler, player runs** (332 markets on SportyBet) | Cricsheet.org | Free ball-by-ball JSON/CSV | Every BBL, IPL, international and county match, about 20k | Medium (new model) |
| B7 | **American football: player passing, rushing and receiving yards, receptions, team totals, quarter totals** (239 markets) | nflverse (GitHub releases) | Free CSV/parquet | Play-by-play and player stats since 1999 | Medium (new model) |
| B8 | Volleyball: total points, set total points, total sets, "will there be a 5th set", team to win a set | OddsPortal results (our collector already works there) | No login | Set scores for each match | Small: add a `volleyball` preset to `leagues.json` |
| B9 | Handball: total goals, team totals, 1st half Over/Under | OddsPortal results | No login | FT and HT scores | Small: same collector |
| B10 | Rugby: total points, team totals, half totals, winning margin | OddsPortal results | No login | FT and HT scores | Small: same collector |
| B11 | Darts: total 180s, player 180s, most 180s, highest checkout, total sets/legs | dartsdatabase.co.uk (verify access) | No login | Match stats with 180s and checkouts for PDC events | Medium |
| B12 | Tennis: aces, double faults, break points (no SportyBet market seen yet, but they sharpen game totals) | TennisMyLife (already downloaded) | Free CSV | Serve stats for each match | Small |
| B13 | Table tennis, boxing, MMA | — | — | SportyBet offers only the winner market, so these are favourite-only | Skip unless favourites show an edge |

**Not recommended:**
- **Basketball:** it already failed out of sample on totals and favourites. Player props would need NBA data, and the pricing is sharp.
- **Correct score, goalscorer, HT/FT and combo markets:** too unlikely to ever reach 82%.

---

## C. Order to work through next

0. **Check SportyBet first.** Before modelling any sport or market, look it up in `SPORTYBET_MARKETS.md`. Only markets with short prices (1.15–1.45) can give Tier 1 legs. Single 50/50 lines can't.

1. **Wire the hockey and tennis passes.** The football passes are live in `gap_picks.py`; see TESTED_MARKETS.md.
2. **B8–B10:** tested on 20 Dec (see TESTED_MARKETS.md). Not wired: SportyBet offers only 50/50 lines there, and the odds-based results look in-play-contaminated (see TESTED_MARKETS.md).
3. **B1:** the Sportradar timeline collector, which unlocks goal kicks, throw-ins, offsides and 1st-half corners. Start the daily archiver at once.
4. **B4:** NHL player shots and saves.
5. **B6 and B7:** cricket and American football, which need new models.

Each step ends the same way: write `reports/<name>_calib.json` and add the type to the BIG set in `tiers.py` only if it
passes the rule above, with league-level weak cells capped at Tier 2.

---

## Full-coverage drive (started 24 Dec 2026 22:15)

Goal: every competition SportyBet lists, in every sport, has enough history to backtest its markets (no "not enough games").
Measured first (5 days of `tracking/sportybet_archive/`): football 192 competitions (44 with no history at all, mostly cups,
UEFA/CONMEBOL club games, English non-league, N. Ireland, Wales); basketball 108, volleyball 61, tennis 42, hockey 37,
handball 24, cricket 20, plus darts, NFL/NCAAF, snooker, futsal, rugby, baseball, table tennis.

| Chain | Source | What | Script |
|---|---|---|---|
| 1 | Sportradar (what SportyBet settles on) | every SportyBet football competition, last ~12 months: goal minutes, cards, corners by minute, team stats | `collect_sr_history.py run` -> `tracking/sportradar_history/` |
| 2 | Flashscore, 4-5 seasons | +132 football competitions (cups, UCL/UEL/UECL, Libertadores, Sudamericana, English non-league, Tercera RFEF groups, Africa, Gulf...) | `collect_fs_more_leagues.py collect` (LEAGUES now 199) -> `flashscore.db` |
| 3 | Flashscore, 4-5 seasons | newly mapped basketball (67 -> 93 of 108), hockey (28 -> 33), volleyball (47 -> 51), handball, futsal, tennis | `collect_fs_sports.py map` + `collect-all` -> `tracking/fs_sports/fs_sports.db` |
| 4 | cricsheet, nflverse, CFBD, Sportradar tennis, Flashscore darts | refresh of the dedicated datasets | `collect_cricket.py`, `collect_nfl.py`, `collect_ncaaf.py refresh`, `collect_sr_tennis.py all`, `collect_darts_fs.py collect --group all` |

Mapping notes: hand-checked overrides in `collect_fs_sports.OVERRIDES` (2026-12-24 block) and the football list in
`collect_fs_more_leagues.LEAGUES` (2026-12-24 block). Left out on purpose: super cups / friendlies (one-off games), and
names with no sure Flashscore match (Spain U19 Division de Honor, Egypt Division 2 B, Bahrain First Division, Japan
Football League, Brazil Superliga B volleyball, Australia WNBL, Estonia I Liiga ...). UTR Pro Tennis Tour is not on
Flashscore (UTR data is separate). Bahrain fix: SportyBet "Bahrain - Premier League" = Flashscore bahrain/premier-league;
"First Division" is the 2nd tier.

Next, when the downloads finish (Phase B): re-run every backtest on the new data (`fl_more_backtest.py`,
`hockeyplus_backtest.py`, court/minor sports backtests, darts, cricket); build the goal-order backtest (fb_more_bt
markets) on Sportradar timelines so all leagues are covered, not only the 22; give cup games each team's history from
ALL its competitions (the current replay uses league games only, so cups barely qualify). Tier rules unchanged: a new
league reaches Tier 1 only on its OWN record (>= 200 games, >= 82%, TEST >= 82%).

### Other sports: every SportyBet competition checked (25 Dec 2026)
- New `oddsportal_bt/collect_sr_sports.py`: Sportradar season fixtures (final + period/quarter/set scores) for every
  non-football competition in the price archive -> `tracking/sr_sports/`. Basketball 99/108 competitions (139k games),
  ice hockey 36/37 (93k), volleyball 52/61 (36k), handball 24/24 (22k), futsal, rugby, snooker, baseball all complete.
- Flashscore: 8 more competitions mapped by hand (team names checked), and tennis doubles added (`--sport tennis-doubles`).
- Combined Flashscore + Sportradar, the only SportyBet competitions with NO free history anywhere:
  TT Elite Series (table tennis, the biggest: ~230 events in 6 days), Russia Pro League (volleyball), U20 Friendly Games
  (hockey), Estonia I Liiga and Belgium Top Division 1 (basketball), Israel Premier League W and Spain Superliga 2 W
  (volleyball), all esports, boxing. Their history builds only from the daily saver `sr_results.py` (since 20 Dec 2026).
  Until then they stay capped at Tier 2 (rule 3).

## Added 26 Dec 2026
| Data | Where | Status |
|---|---|---|
| SportyBet results history (any sport; `factsCenter/eventResultList`, keeps ~365 days, points/scores per period, no prices) | `tracking/sporty_results/{sportId}/` via `oddsportal_bt/sporty_results_collect.py <sport>` | Table tennis (20) downloaded: 399,151 matches 26 Dec 2025 - 25 Dec 2026. Other sports: not yet |
| MODUS Super Series match stats (180s, averages, 100+/140+, checkouts) | `tracking/darts/modus/matches.jsonl` via `oddsportal_bt/modus_collect.py` (modussuperseries.com, public, resumable) | 20,372 matches Sep 2022 - Dec 2026. Re-run to add new matches |

