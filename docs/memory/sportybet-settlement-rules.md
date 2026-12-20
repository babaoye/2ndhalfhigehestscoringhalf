---
name: sportybet-settlement-rules
description: SportyBet's own settlement rules that models must match (read headless from sportybet.com/ng/help?nav=sports on 2026-12-20): player-prop voids, OT, shootout
metadata:
  type: reference
---

The rules were read on 2026-12-20 from https://www.sportybet.com/ng/help?nav=sports, using headless Chrome with a temporary profile (no login).

The user's instruction: never assume a settlement rule. Verify it from SportyBet's rules or the data, and download more data when a sample is too small.

- **Ice Hockey:**
  - Markets cover regular time only, unless the market name says otherwise (period, overtime and shootout markets are exceptions).
  - When a shootout decides the game, +1 goal is added to the winner and to the total, in ALL markets.
  - **Player Markets:** "If a goalie does not start the game, the bet will be voided."
  - **Nothing is said about skaters who don't play. This is unverified,** so book skater props only after line-ups are confirmed.
- **Football player markets:**
  - Void if the player does not take part. Otherwise valid, whatever his minutes.
  - Player Shots, Shots On Goal, Assists, Passes, Tackles, To Be Carded, Not To Score and H2H are valid only if the player STARTS.
- **Basketball player markets:** void if the player does not take part.
- **Baseball player markets:** void if the player is not in the starting line-up. Extra innings count.
- **Football bookings:** yellow = 1, red or yellow-red = 2, at most 3 per player. Booking points: 10 / 25, at most 35.
- **NHL data check (verified):** box-score SOG include overtime and exclude the shootout, which matches the props' "incl. overtime". See oddsportal_bt/nhl_props_backtest.py.

Related: [[fd-calibration]], [[data-collection-schedule]].
