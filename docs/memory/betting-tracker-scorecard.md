---
name: betting-tracker-scorecard
description: "Real results of the user's SportyBet 500-naira-to-200M jackpot project as of 2026-12-18 (tracking/picks_log.csv)"
metadata:
  node_type: memory
  type: project
  originSessionId: 822fa1be-f9d5-4c0d-b21a-ba14c44b487a
  modified: 2026-12-19T21:14:42.572Z
---

User's goal: turn a 500 naira stake into 200M naira with one large SportyBet accumulator (target odds ~300k-400k). Pipeline lives in oddsportal_bt/ (jackpot.py, book_*.py, reports/) and tracking/track.py. The user's old computer broke, and they restored the files on a new one on 2026-12-18. That machine needed `pip install requests certifi pycryptodome`.

Scorecard on 2026-12-18 after settling: 727 legs settled, 72.9% won against the 77.1% SportyBet's odds implied, -4.3% per bet. 55 tickets booked. Every ticket above about 8x odds lost. The jackpot tickets lost 16-22 legs each (P3ZUM5 lost 22 of 51; JZ9A7A lost 16 of 80).

The original project was "Highest Scoring Half = 2nd half" (SportyBet market 52, price about 2.05-2.15). Checked on 2026-12-19:
- In the 119k-game backtest the 2nd half is the highest-scoring half about 44% of the time. The best filter reached 48.7% on test data, against the 47-49% needed just to break even.
- SportyBet's price loses 3-10% per bet in every band.
- The 25-game paper test (UU95YN, 2026-11-28 to 12-06) went 10/25, -16.6%. The half-time live test's flagged bets went 2/7.
- Conclusion: there is no edge, and a leg that wins under 50% cannot go on an accumulator.

**Why:** the data shows the leg-selection rules do not beat the bookmaker, so a long accumulator is a lottery ticket.
**How to apply:** tell the user the real numbers plainly before booking more jackpots. Steer them toward short tickets built from leg types that hold up in [[betting-tracker-scorecard]], and keep logging every booked code with track.py.

**Accumulator bonus (added 2026-12-20):** a winning stranger's ticket the user showed (15 legs of market 52 "2nd half" at
~2.0-2.25, ₦20 -> ₦1.28M) paid a 27% bonus on top of the odds. With a 27% bonus on 15 legs, a leg only needs
win x price >= 0.984 (not 1.00). Plain market 52 "2nd half" (45.2% over 10,279 Sportradar games, median price 2.10)
gives 0.949, so it still loses. The best filter (hsh_team_test.txt: train 46.6%, TEST 48.7%) is near break-even to
slightly positive WITH the bonus, but a 15-leg ticket still hits only about 1 in 50,000-150,000. SportyBet's real
bonus table (percent per leg count, minimum odds per leg) is NOT verified yet; the user was asked for it.

- **FootyStats' own predictions tested for 'Highest Scoring Half = 2nd half' (2026-12-23, oddsportal_bt/fs_hsh_bt.py, reports/fs_hsh_bt.txt).** 29,710 games, 22 leagues; fitted before 2025-07-01, tested after (9,364 games). Base rate 44.4%. Every FootyStats pre-match number (2H/1H goal %, xG, goal averages, odds) gives 42-48% in every band. A model combining all of them reaches only 45.1-45.7% in its top 10% on TEST. SportyBet's ~2.10 needs 47.6% (46.8% with bonus). Before kick-off, which half scores more cannot be predicted from public stats. FootyStats' '2H Over 0.5 %' is also overconfident: when it says 90%+, the real rate is 81%. What is left: (1) live at HT 0-0, where this bet equals 2H Over 0.5 (ht_logger.py records SportyBet's halftime prices); (2) price only: take '2nd half' only when SportyBet prices it high (2.25+ needs 44.4%, which is the base rate). Test this on the price archive after about 3 weeks; on 20-22 Dec, 277 games won 49.5% at ~2.09.
