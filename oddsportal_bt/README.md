# OddsPortal backtest engine (football + basketball)

Tests betting rules against **real historical bookmaker odds** (opening and closing, per bookmaker)
and real scores from OddsPortal. OddsPortal keeps odds for finished games going back years, so this
isn't limited to the ~7 days that API-Football / API-Basketball keep.

```
op_client.py   OddsPortal ajax client (AES decode, disk cache, rate limit)
collect.py     download finished matches + odds into op_backtest.db (SQLite)
markets.py     market catalogue + settlement (incl. Asian quarter lines, pushes, OT)
backtest.py    run rules, scan all markets, accumulator simulation, CSV export
leagues.json   league presets (football_top, football_second, basketball_top)
strategies/    example rule files
```

Needs Python 3 + `pycryptodome` (already installed here).

## 1. Collect data

```bash
# finished matches (cheap: 50 games per request)
python collect.py preset football_top --seasons 2        # current + last season of every league in the preset
python collect.py league basketball/usa/nba --seasons 3
python collect.py dates --sport football --from 2026-10-01 --to 2026-11-07   # OddsPortal "popular" games per day

# odds for those matches (1 request per match + 1 per market; ~3 s per football match)
python collect.py odds --sport football --since 2026-09-01
python collect.py odds --sport football --markets OU_1H OU_2H --leagues premier-league championship
python collect.py odds --sport basketball --workers 4

python collect.py status        # what is in the database
```

Every response is cached in `cache/http/`, so an interrupted run carries on where it stopped.
Increase or decrease politeness with the env var `OP_MIN_INTERVAL` (seconds between requests, default 0.35).

Any league on OddsPortal works. Use the path from its URL, e.g.
`oddsportal.com/football/japan/j2-league/results/` → `football/japan/j2-league`.

### Markets

| sport | key | what |
|---|---|---|
| football | `1X2_FT` `1X2_1H` | match result (home/draw/away) |
| | `DC_FT` | double chance (1X / 12 / X2) |
| | `DNB_FT` | draw no bet |
| | `BTTS_FT` | both teams score (yes/no) |
| | `OU_FT` `OU_1H` `OU_2H` | goals over/under, any line (0.5 … 6.5, quarter lines) |
| | `AH_FT` | Asian handicap (line = home handicap) |
| basketball | `ML_OT` | moneyline incl. OT |
| | `OU_OT` `OU_1H` `OU_2H` `OU_Q1` | points totals (`line main` = most balanced line) |
| | `AH_OT` `AH_1H` | point spread |

The full-time football market is the 90-minute score (extra time is excluded). Basketball `_OT` markets include overtime.

## 2. Backtest

```bash
python backtest.py quick --sport football --market OU_1H --sel over --line 0.5 --min-prob 0.70 --by-league
python backtest.py quick --sport basketball --market OU_1H --sel over --line main --price bk:417
python backtest.py run strategies/football.json --acca 3 5
python backtest.py scan --sport football                 # every market x selection x probability band
python backtest.py bookies                               # bookmaker ids -> names
```

Options:

* `--sel`: an outcome (`over`, `home`, `yes`, `1X` …), or `fav`, `dog` or `all`
* `--price`: `avg` (average of all books, the default), `bk:<id>` (one bookmaker, e.g. `bk:417` 1xBet,
  `bk:849` BetKing), or `max` (best price across books; you can't get this at a single account, so it's informational only)
* `--timing`: `close` (closing prices, the default) or `open` (opening prices; filters then only see opening info)
* `--fair`: `avg` (de-vigged average of all books, the default) or `sharp` (de-vigged Pinnacle / BetInAsia /
  Betfair Exchange price). This sets the "exp" column, the probability filters and CLV.
* `--min-prob / --max-prob`: the bookies' de-vigged chance of the selection
* `--min-odds / --max-odds`, `--min-books`, `--min-edge` (price × fair prob − 1)
* `--move-min / --move-max`: change in the fair probability from open to close (+0.04 = shortened 4 points)
* `--leagues` / `--exclude`: substring match on league url / name / country
* `--from / --to`: date range, for checking a rule on games it was never tuned on
* `--acca 3 5`: also simulates daily 3- and 5-leg tickets built from the qualifying bets
* `--csv bets.csv`: writes every bet out

Strategy files are JSON lists that use the same field names (see `strategies/`).

### Reading the output

```
ALL      n=412  won 81.3% vs exp 77.9% (z +1.66)  avg odds 1.24  profit +3.1u  ROI +0.8% (t +0.40)  CLV -4.9%
1st half ...
2nd half ...
verdict: beats the bookies' price in BOTH halves
```

* **exp**: how often the bookies (de-vigged) expected the bet to win. A rule only has an edge if *won* is above *exp*.
* **z**: how many standard errors above expectation. Around 2+ starts to mean something, but see the next point.
* **ROI / profit**: flat 1-unit stakes at the chosen price. A rule can beat *exp* and still lose money to the margin.
* **CLV**: value of your price against the closing fair price. With `--price avg --timing close` this is just the
  bookmaker margin (negative). It's meaningful with `--timing open` or a single bookmaker.
* **1st/2nd half**: the bets split by date. A rule that only works in one half is most likely luck.
* `scan` tests 100+ rules at once, so it prints the z-score needed to beat luck across that many tries (Bonferroni).
  Anything interesting should be re-run with `--from` on later dates before you trust it.

## Limits

* OddsPortal picks the bookmaker list **on its side, from where the visitor appears to be** (the `geo=` parameter
  and the bookmaker code in the URLs make no difference). From here it has served two different sets:
  1xBet / 22Bet / Melbet / BetKing / Stake … and later the same plus **Betfair Exchange (44)** and
  **BetInAsia (575)**, minus BetKing. Pinnacle (18) and Bet365 (16) haven't been served from this connection.
  SportyBet isn't on OddsPortal at all.
* `--fair sharp` uses Betfair Exchange / BetInAsia (or Pinnacle if it ever appears) as the "true" price, the role
  Pinnacle normally plays. Games downloaded while those books weren't served are skipped in that mode.
  `collect.py odds --refresh` re-downloads games and merges in whatever books are visible now (nothing is lost).
* No team-total markets (home team over 0.5, etc.) — OddsPortal doesn't carry them.
* The "popular games by day" source (`collect.py dates`) only covers the games OddsPortal promotes. For full
  coverage of a league, use `league` / `preset`.
