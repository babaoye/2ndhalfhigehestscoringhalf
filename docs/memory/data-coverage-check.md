---
name: data-coverage-check
description: "Judge \"do we have all the data\" against what SportyBet actually lists (sports + competitions), never only against DATA_GAPS.md"
metadata:
  node_type: memory
  type: feedback
  originSessionId: 822fa1be-f9d5-4c0d-b21a-ba14c44b487a
  modified: 2026-12-20T21:01:03.328Z
---

When asked whether data is complete, measure coverage against the competitions SportyBet lists (count events per sport/tour in
tracking/sportybet_archive/*/*.jsonl.gz) and say per sport what we hold vs what is missing, with real counts.

**Why:** On 2026-12-20 I said "almost all downloaded" by checking only the DATA_GAPS.md list; the user pointed out whole sports
(table tennis 261 events/day, baseball, futsal, snooker, UTR tennis, most basketball/volleyball/hockey comps) had no data, and
asked me not to give unverified answers ("dont always give me those kind of false alarms without verification").

**How to apply:** Run the per-sport/competition count first, compare with what's on disk, then answer. Wants Flashscore (and any
free source) used to fill every gap; see [[data-collection-schedule]] and [[fd-calibration]].
