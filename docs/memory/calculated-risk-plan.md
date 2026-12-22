---
name: calculated-risk-plan
description: "The user's agreed betting approach - quality-threshold tiers, each tier its own ticket, never mixed, no game on two tickets"
metadata:
  node_type: memory
  type: feedback
  originSessionId: 822fa1be-f9d5-4c0d-b21a-ba14c44b487a
  modified: 2026-12-19T20:30:42.928Z
---

On 2026-12-19 the user asked for "calculated risks": they still want to win big, but not on blind jackpots.

- Tiers come from fixed quality thresholds (oddsportal_bt/tiers.py). A leg is never moved up to fill a tier. Tier 1 is the main daily slip.
- **Tiers are always kept apart** (the user confirmed this on 2026-12-19): "it good that we always separate the tiers, tier 1 separate, tier 2 separate, not mixing the games together".
  - Each tier gets its own ticket.
  - No ticket mixes tiers, so no Tier 1+2 long shots.
  - A game appears on only one ticket.
  - Build the tickets with `longshot.py 1e12 --tier=1 --book`, then `--tier=2`. It skips games already on that day's other tier ticket.
- Live betting is off until the live paper test (tracking/live_paper.py) shows a rule that beats SportyBet's price.
- Every booked code goes into tracking/track.py and is settled the next day.

**Why:** the user pushes for 200M jackpots, but the tracker shows the long tickets keep losing. They accepted calculated risk as the compromise. On 2026-12-19, one Tier-1-labelled leg (Osasuna first-half bookings) sat on 4 tickets and sank all of them; the user then asked for separate, non-overlapping tiers. See [[betting-tracker-scorecard]] and [[fd-calibration]].
**How to apply:** each day, settle the tracker, rescan, then book one Tier 1 ticket and one separate Tier 2 ticket. Never repeat a game across tickets. Say plainly when a day has too few Tier 1 legs, rather than lowering the bar.

**Value gate (user rule 2026-12-20):** book a leg only if backtested win rate × live price ≥ 1.02. Break-even = 1/price. When first applied, it would have removed 114 of 126 legs from that day's Tier 2 ticket and 10 of 37 from the combined Tier 1 ticket. Enforced in book_batch.book() and longshot.py.
**Why:** the basketball research (reports/Proven basketball betting edges.md) showed that a high win rate alone loses when the price is below 1/win rate; accumulators compound that loss.
**How to apply:** never waive the gate to fill a ticket; a short ticket is expected.

**Chance limit (user rule 2026-12-08, restated 2026-12-22):** every ticket's all-win chance (product of backtested win rates) must be 1 in 4,800 or better. On 22 Dec I booked 93- and 86-leg tickets (1 in ~500k) and the user corrected me. The 200M ticket = legs by ln(est)/ln(price) until odds 400k (58 legs, 1 in 2,390 on 22 Dec). Enforced in longshot.py (--max-chance=) and jackpot.py.
**Max 50 selections (user 2026-12-22):** SportyBet takes at most 50 legs per ticket; booking more creates a code that cannot be played. On 22 Dec the best 50 football Tier 1 legs reached only 114k odds (₦57M), so the 200M ticket was not possible that day. longshot.py stops at 50 legs.
