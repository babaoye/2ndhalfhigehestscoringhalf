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
