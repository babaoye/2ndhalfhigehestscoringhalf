---
name: sportybet-bonus
description: SportyBet multibet bonus measured from real betslips 2026-12-20 (rates by leg count, cap, qualifying odds) and how to read it
metadata:
  type: reference
---

SportyBet help (Others > Bonuses and Gifts): bonus paid on a WON multibet with 2+ qualifying selections (odds >= 1.2);
the rate is "dynamic" (number of qualifying selections + leagues + markets), from up to 3% to as high as 1,000%.

Measured 2026-12-20 with `oddsportal_bt/sporty_bonus.py` (headless Chrome reads "Max bonus" off a share code's betslip;
temporary profile deleted each run). Same rates for market 52 "2nd half" and 1X2 "Home":
2 legs 1.8%, 3 3.0%, 4 4.8%, 5 7.2%, 6 9.6%, 8 15.0%, 10 19.8%, 12 22.2%, 15 27.0%, 20 42.0% of the win (stake x odds).
The bonus collapses at huge potential wins (≈₦170-200M bonus cap at ₦100 stake), so very long tickets lose it.
Worth about 1.5-1.8% per qualifying leg. Legs under 1.20 do not count. Re-check monthly (`python sporty_bonus.py probe`).
Use in ticket value: product(win rate x price) x (1 + bonus); see [[betting-tracker-scorecard]], [[calculated-risk-plan]].
