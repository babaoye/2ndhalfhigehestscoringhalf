# Multi-Sport Prediction Platforms: Architecture, APIs & Basketball Backtest Report

* **Date:** 2026-12-22
* **Backtest Script:** `oddsportal_bt/statsinsider_bt.py` (raw cache: `oddsportal_bt/cache_si/`)
* **Saved Outputs:** `oddsportal_bt/reports/statsinsider_nba_bt.txt`, `oddsportal_bt/reports/statsinsider_cbb_bt.txt`

---

## 1. Platform Architecture & Public Access Audit (17 Platforms Probed)

Probed with standard HTTP requests (zero anti-bot/Cloudflare bypassing):

### A. Blocked by Cloudflare (`HTTP 403` — Do Not Use for Automated Feeds)
* `forebet.com` — PHP + MySQL + Cloudflare (`Just a moment...`). Black-box historical Poisson/efficiency model; no public API or audited ROI log. Independent football audits put 1X2 accuracy around `49–52%` (negative flat ROI after vig); no independent basketball backtest exists.
* `scores24.live` — React/Next.js frontend + Cloudflare (`Just a moment...`). Trend-matching rule engine (`H2H` + recent streaks), not a calibrated probability model; no public predictions API.
* `oddspedia.com`, `tipstop.co`, `oddschecker.com`, `predictz.com` — Cloudflare-gated (`403`).

### B. Open With Clean JSON APIs (`HTTP 200`, No Login, No Cloudflare)
| Platform | Backend / API Endpoint | Sports Covered | What It Exposes |
|---|---|---|---|
| **StatsInsider** *(Cipher Sports / Dimers sister site)* | `https://levy-edge.statsinsider.com.au/round/matches?Sport={SPORT}&Round={R}&Season={S}&strip=true&best_bets=true` | `NBA`, `CBB`, `WNBA`, `NFL`, `CFB`, `NHL`, `MLB`, `EPL`, `AFL`, `NRL` | **10,000-sim pre-game model** (`PythagHome/Away`, `PredHomeScore`, `PredAwayScore`, `PredMargin`, `PredTotal`), **player-level `projectedBoxScore`** (`points`, `rebounds`, `assists`, `three_points`, `pra`, `steals`, `blocks`), real bookmaker odds (`aggregatedBettingInfo`), and Q1–Q4 + final scores (`LiveData`). |
| **Action Network** | `https://api.actionnetwork.com/web/v2/scoreboard/{league}?date=YYYYMMDD` *(also Next.js `__NEXT_DATA__`)* | `nba`, `ncaab`, `nfl`, `nhl`, `mlb`, `soccer`, etc. | Multi-book odds (`markets`), team metadata, and **public bet counts (`num_bets`)** across historical and live dates (`47` NCAAB games on `2025-01-15`). |
| **ESPN Analytics** *(already tested by user)* | `sports.core.api.espn.com/v2/sports/basketball/leagues/{nba\|mens-college-basketball}/events/{id}/competitions/{id}/{probabilities\|odds}` | `NBA`, `NCAAB`, `WNBA`, `NFL`, `NCAAF` | Pre-game BPI win probabilities + historical ESPN BET closing lines. |
| **Polymarket / Kalshi** | `gamma-api.polymarket.com` / `api.elections.kalshi.com` | Global sports event contracts | Real-money crowd-priced probabilities (no historical closing archive for small leagues). |

### C. Open HTML Pages (`HTTP 200`, No Cloudflare — No Clean Historical Model JSON Found Yet)
`dimers.com` (`200`), `bettingpros.com` (`200`, Apache; references `api.bettingpros.com/docs/`), `covers.com` (`200`, ASP.NET Kestrel), `teamrankings.com` (`200`, Apache), `sportytrader.com` (`200`), `pickswise.com` (`200`), `sportsline.com` (`200`), `scoresandstats.com` (`200`), `vitibet.com` (`200`, Apache), `statarea.com` (`200`, nginx).

---

## 2. Head-to-Head Basketball Backtest: StatsInsider vs. ESPN vs. Bookmakers

**Leakage Audit (`CBB`, `n=263` sampled):** `PreData.LastUpdated - MatchData.Date` has **median `-27.9` minutes** (updated 28 minutes *before* tip-off; `259/263` ≤ `+15` min, `0/263` > `+120` min). Confirmed genuine pre-game predictions.

### A. Overall Calibration (Brier Error Score — Lower Is Better)
| Platform & League | Games | Model Brier | Market Brier | Gap vs. Market |
|---|---:|---:|---:|---:|
| **ESPN — NBA** *(user benchmark)* | 3,910 | `0.2012` | `0.1958` | `+0.0054` (worse) |
| **StatsInsider — NBA (ALL)** | **1,347** | **`0.1930`** | `0.1915` | **`+0.0015`** (much closer; `OLDER`: `0.1984` vs `0.1986` beat market) |
| **StatsInsider — CBB (ALL)** | **7,312** | `0.1676` | `0.1639` | `+0.0037` (`NEWER`: `0.1512` vs `0.1505` nearly tied) |

**Verdict on Model Quality:** **StatsInsider's 10,000-sim engine is meaningfully better calibrated than ESPN BPI on NBA** (`+0.0015` behind market vs. ESPN's `+0.0054` behind market).

### B. Raw Win Rates by Model Probability Band (Older vs. Newer)

| Favourite Chance | ESPN NBA (Old / New) | StatsInsider NBA (Old / New / ROI) | StatsInsider CBB (Old / New / ROI) |
|---|---|---|---|
| `70–80%` | `75.6%` (581) / `73.6%` (428) | `73.6%` (231) / `76.7%` (219) / `-2.4%` | `73.9%` (1094) / `72.6%` (329) / `-1.2%` |
| `80–85%` | `85.5%` (214) / `84.9%` (126) | `87.5%` (64) / `86.4%` (66) / `-0.5%` | `81.0%` (436) / `79.5%` (127) / `-1.9%` |
| `85–90%` | `83.6%` (146) / `87.2%` (109) | **`97.1%` (34) / `92.3%` (52) / `+1.7%`** | `88.3%` (435) / `86.9%` (175) / `-0.5%` |
| `90–95%` | `93.8%` (65) / `92.9%` (42) | **`100.0%` (7) / `100.0%` (15) / `+4.2%`** | `93.3%` (390) / `92.7%` (179) / `+0.8%` |
| `95–100%` | — | `100.0%` (2) / `+0.9%` | `98.5%` (536) / `99.4%` (510) / `+0.4%` |

*(Important: Most `85–100%` favourites pay `1.02–1.18`, below the `1.20` Tier 1 floor.)*

### C. Realistic `1.20–1.60` Price Filter + Model Beats Market (`SI >= X%` and `SI - Market >= edge`)
* **StatsInsider NBA (`SI >= 70% +0% edge`, all prices):** `75.0%` won vs market `71.9%`, **`+0.8%` ROI** (`n=204`; `NEW`: `78.2%`, **`+4.0%` ROI**, `n=110`). However, **`SI >= 80% +0% edge`** only happened **`13` times** (`84.6%`, `-1.4%` ROI) — StatsInsider rarely disagrees with the NBA market at `80%+`.
* **StatsInsider CBB (clean `1.20–1.60` odds filter after removing 3 stale-odds rows like `101.0`):**
  * `SI >= 75% +3% edge`: `76.0%` won, `avg@1.32`, **`+0.4%` ROI** (`n=417`; `NEW`: `78.8%`, `+4.0%` ROI, `n=99`)
  * `SI >= 80% +3% edge`: `78.8%` won, `avg@1.26`, **`-1.0%` ROI** (`n=137`; `NEW`: `80.6%`, `+0.7%` ROI, `n=31`)
  * `SI >= 85% +0% edge`: `75.0%` won, `avg@1.23`, **`-6.7%` ROI** (`n=28`)
  * **Outlier audit catch:** Without capping `odds <= 1.60`, 3 bad/stale rows in `CBB` (`BYU/UCF` at `101.0`, `USA/COPP` at `6.02`, `MVSU/MAN` at `3.19`) artificially inflated raw ROI — caught and removed.

### D. Spreads & Totals (StatsInsider Disagrees With Book Line)
* **CBB Spreads (did NOT hold out of sample):**
  * `|edge| >= 3.0 pts`: `OLD` `55.0%` (`+4.4%` ROI, `n=436`) → **`NEW` `50.7%` (`-3.2%` ROI, `n=203`)**
  * `|edge| >= 5.0 pts`: `OLD` `55.8%` (`+5.1%` ROI, `n=226`) → **`NEW` `51.3%` (`-2.4%` ROI, `n=117`)**
* **CBB Totals:** Dead (`49.2%–50.1%`, `-3.8%` to `-7.1%` ROI).
* **NBA Spreads:** Too few large disagreements (`>= 3.0 pts`: `n=21`, `57.1%`, `+8.2%` ROI — noise).
* **NBA Totals anomaly (`27.6%`, `-54.2%` ROI):** Likely a data quirk in `aggregatedBettingInfo` (`OverOdds`/`TotalLine` mismatch on older 2024 rounds) — do not use StatsInsider `TotalLine` ROI for NBA without auditing those 2024 rows first.

---

## 3. Bottom Line: Which Platform Should You Use for Basketball?

1. **Best prediction platform found so far (open, free, no login, multi-sport):** **StatsInsider (`levy-edge.statsinsider.com.au`)**
   * Beats ESPN BPI on NBA calibration (`0.1930` vs `0.2012`), covers **NBA, CBB, WNBA, NFL, CFB, NHL, MLB, EPL, AFL, NRL**, and includes **projected player box scores** (`points`, `rebounds`, `assists`, `3PT`, `PRA`) — something neither ESPN nor Forebet gives you in clean JSON.
2. **Tier 1 Verdict (82%+ at `1.20+` on unseen games):** **Neither ESPN nor StatsInsider reaches Tier 1 on NBA or CBB game winners / spreads / totals.** Both track closing market prices tightly; bookmakers price basketball game winners cleanly enough that `1.20–1.45` disagreements rarely clear `82%+` with positive ROI.
3. **Two High-Leverage Things We *Can* Still Test Using What We Just Discovered:**
   * **StatsInsider `projectedBoxScore` (NBA player props)** — test pre-game player projections (`points`, `rebounds`, `assists`, `3PT`, `PRA`) against actual box scores.
   * **StatsInsider `NBA` `85–95%` signal combined with ActionNetwork public betting % (`num_bets`)** — watch whether `SI >= 85%` favourites (`94.2%` won in `n=86`, `100%` in `90–95%` `n=22`) keep holding in live tracking once we hit `200+` games.
   * **Multi-sport bonus:** `levy-edge.statsinsider.com.au` also works for **`NFL`, `CFB`, `NHL`, `MLB`, `EPL`, `AFL`, `NRL`** — we can run this exact same script (`statsinsider_bt.py --sport NHL`) in minutes to test if StatsInsider beats the market in softer sports.
