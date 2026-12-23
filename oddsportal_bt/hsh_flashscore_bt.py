"""Walk-forward backtest of 2nd-Half Highest Scoring Half (HSH) and Live HT 0-0 / 2H Goals
using Flashscore's 32,131+ matches with FT + 1H + 2H goals, shots, SOT, corners, and xG.

Splits strictly by timestamp (train < 2025-07-01, test >= 2025-07-01) with zero lookahead.
Tests:
  A) Pre-match 2H HSH (2H > 1H): rolling team 2H-vs-1H goal diff, shot diff, xG diff, corner diff
  B) Live Halftime strategies (uses ONLY 1H actual stats at HT, predicting 2H outcomes!):
       - HT 0-0 -> 2H Over 0.5 / Over 1.5 (filtered by 1H total shots, 1H SOT, 1H corners, 1H xG)
       - HT 0-0 -> 2H Highest Scoring Half (same as 2H Over 0.5!)
       - HT 1-goal game (1-0/0-1) -> 2H Over 0.5 / 1.5 / 2H > 1H
       - Pre-match favourite trailing or drawing at HT (no odds needed: team-strength proxy via rolling PPG/GD)
"""
from __future__ import annotations

import datetime as dt
import json
import sqlite3
from collections import defaultdict, deque
from pathlib import Path
from typing import Any, Dict, List

HERE = Path(__file__).resolve().parent
DB_PATH = HERE / "flashscore.db"
REPORT_PATH = HERE / "reports" / "hsh_flashscore_bt.txt"

SPLIT_TS = int(dt.datetime(2025, 7, 1, tzinfo=dt.timezone.utc).timestamp())


def load_matches() -> List[Dict[str, Any]]:
    con = sqlite3.connect(DB_PATH)
    rows = con.execute(
        """
        SELECT event_id, league, season, timestamp, home_team, away_team,
               home_score, away_score, home_ht, away_ht, home_2h, away_2h,
               home_1h_json, away_1h_json, home_2h_json, away_2h_json
        FROM fs_matches
        WHERE stats_source != 'none' AND stats_source != ''
          AND home_score IS NOT NULL AND away_score IS NOT NULL
          AND (home_ht IS NOT NULL OR home_2h IS NOT NULL)
          AND timestamp IS NOT NULL
        ORDER BY timestamp ASC
        """
    ).fetchall()
    con.close()
    out = []
    for r in rows:
        h_ft, a_ft = int(r[6]), int(r[7])
        if r[8] is not None and r[9] is not None:
            h_1h, a_1h = int(r[8]), int(r[9])
            h_2h = int(r[10]) if r[10] is not None else (h_ft - h_1h)
            a_2h = int(r[11]) if r[11] is not None else (a_ft - a_1h)
        elif r[10] is not None and r[11] is not None:
            h_2h, a_2h = int(r[10]), int(r[11])
            h_1h, a_1h = h_ft - h_2h, a_ft - a_2h
        else:
            continue
        if h_1h < 0 or a_1h < 0 or h_2h < 0 or a_2h < 0:
            continue
        s1h = json.loads(r[12]) if r[12] else {}
        s1a = json.loads(r[13]) if r[13] else {}
        s2h = json.loads(r[14]) if r[14] else {}
        s2a = json.loads(r[15]) if r[15] else {}
        out.append({
            "id": r[0], "league": r[1], "season": r[2], "ts": int(r[3]),
            "home": r[4], "away": r[5],
            "g1": h_1h + a_1h, "g2": h_2h + a_2h,
            "h_ft": h_ft, "a_ft": a_ft, "h_1h": h_1h, "a_1h": a_1h,
            "hsh_2h": 1 if (h_2h + a_2h) > (h_1h + a_1h) else 0,
            "hsh_1h": 1 if (h_1h + a_1h) > (h_2h + a_2h) else 0,
            "hsh_eq": 1 if (h_1h + a_1h) == (h_2h + a_2h) else 0,
            "sh1": s1h.get("shots"), "sa1": s1a.get("shots"),
            "sot1h": s1h.get("shots_on_target"), "sot1a": s1a.get("shots_on_target"),
            "c1h": s1h.get("corners"), "c1a": s1a.get("corners"),
            "xg1h": s1h.get("xg"), "xg1a": s1a.get("xg"),
            "sh2h": s2h.get("shots"), "sh2a": s2a.get("shots"),
            "xg2h": s2h.get("xg"), "xg2a": s2a.get("xg"),
        })
    return out


def pct(hits: int, n: int) -> str:
    return f"{hits / n * 100:5.1f}% (n={n:5})" if n else "    -        "


def main() -> None:
    ms = load_matches()
    lines = [f"=== Flashscore 2H Highest Scoring Half & Live HT Backtest ({len(ms)} matches) ==="]
    old_all = [m for m in ms if m["ts"] < SPLIT_TS]
    new_all = [m for m in ms if m["ts"] >= SPLIT_TS]
    lines.append(f"Split <2025-07-01: {len(old_all)} | >=2025-07-01: {len(new_all)}")
    lines.append(
        f"Base rates ALL: 2H>1H={pct(sum(m['hsh_2h'] for m in ms), len(ms))} | "
        f"1H>2H={pct(sum(m['hsh_1h'] for m in ms), len(ms))} | "
        f"Equal={pct(sum(m['hsh_eq'] for m in ms), len(ms))}"
    )

    # --- A) PRE-MATCH ROLLING TEAM STATS (no lookahead) ---
    team_hist: Dict[str, deque] = defaultdict(lambda: deque(maxlen=15))
    pre_rows = []
    for m in ms:
        th, ta = team_hist[m["home"]], team_hist[m["away"]]
        if len(th) >= 8 and len(ta) >= 8:
            # rolling 2H - 1H goal diff, shot diff, 2H goal avg, xG diff
            avg = lambda dq, idx: sum(x[idx] for x in dq) / len(dq)
            h_gd = avg(th, 0); a_gd = avg(ta, 0)
            h_2g = avg(th, 1); a_2g = avg(ta, 1)
            h_sd = avg(th, 2); a_sd = avg(ta, 2)
            pre_rows.append((
                m["ts"] >= SPLIT_TS,
                m["hsh_2h"],
                (m["g2"] >= 1),
                (m["g2"] >= 2),
                (h_gd + a_gd) / 2.0,
                (h_2g + a_2g) / 2.0,
                (h_sd + a_sd) / 2.0,
            ))
        # update AFTER recording
        gdiff = m["g2"] - m["g1"]
        sdiff = 0.0
        if m["sh2h"] is not None and m["sh2a"] is not None and m["sh1"] is not None and m["sa1"] is not None:
            sdiff = (m["sh2h"] + m["sh2a"]) - (m["sh1"] + m["sa1"])
        team_hist[m["home"]].append((gdiff, m["g2"], sdiff))
        team_hist[m["away"]].append((gdiff, m["g2"], sdiff))

    lines.append("\n== A) PRE-MATCH 2H > 1H (rolling 15-game 2H-1H goal diff, no lookahead) ==")
    for lo, hi in [(-99, 0.0), (0.0, 0.3), (0.3, 0.6), (0.6, 1.0), (1.0, 99)]:
        o = [r for r in pre_rows if not r[0] and lo <= r[4] < hi]
        n = [r for r in pre_rows if r[0] and lo <= r[4] < hi]
        lines.append(f"  2H-1H goal diff [{lo:4.1f},{hi:4.1f}): OLD {pct(sum(r[1] for r in o), len(o))} | NEW {pct(sum(r[1] for r in n), len(n))}")

    lines.append("\n== A2) PRE-MATCH 2H > 1H by rolling 2H-1H SHOT diff ==")
    for lo, hi in [(-99, 0.0), (0.0, 1.5), (1.5, 3.0), (3.0, 5.0), (5.0, 99)]:
        o = [r for r in pre_rows if not r[0] and lo <= r[6] < hi]
        n = [r for r in pre_rows if r[0] and lo <= r[6] < hi]
        lines.append(f"  2H-1H shot diff [{lo:4.1f},{hi:4.1f}): OLD {pct(sum(r[1] for r in o), len(o))} | NEW {pct(sum(r[1] for r in n), len(n))}")

    lines.append("\n== A3) PRE-MATCH 2H Over 0.5 & Over 1.5 by rolling 2H goals/match ==")
    for lo, hi in [(0.0, 1.3), (1.3, 1.6), (1.6, 1.9), (1.9, 2.3), (2.3, 9.0)]:
        o = [r for r in pre_rows if not r[0] and lo <= r[5] < hi]
        n = [r for r in pre_rows if r[0] and lo <= r[5] < hi]
        lines.append(
            f"  2H avg [{lo:.1f},{hi:.1f}): "
            f"O0.5 OLD {pct(sum(r[2] for r in o), len(o))} NEW {pct(sum(r[2] for r in n), len(n))} | "
            f"O1.5 NEW {pct(sum(r[3] for r in n), len(n))}"
        )

    # --- B) LIVE HALFTIME 0-0 -> 2H Over 0.5 (= 2H Highest Scoring Half!) ---
    ht00 = [m for m in ms if m["g1"] == 0]
    lines.append(f"\n== B) LIVE HALFTIME 0-0 ({len(ht00)} matches) -> 2H Over 0.5 (= 2H HSH!) & 2H Over 1.5 ==")
    for label, cond in [
        ("ALL HT 0-0", lambda m: True),
        ("1H Shots >= 10", lambda m: (m["sh1"] is not None and m["sa1"] is not None and (m["sh1"] + m["sa1"]) >= 10)),
        ("1H Shots >= 14", lambda m: (m["sh1"] is not None and m["sa1"] is not None and (m["sh1"] + m["sa1"]) >= 14)),
        ("1H SOT >= 4", lambda m: (m["sot1h"] is not None and m["sot1a"] is not None and (m["sot1h"] + m["sot1a"]) >= 4)),
        ("1H SOT >= 6", lambda m: (m["sot1h"] is not None and m["sot1a"] is not None and (m["sot1h"] + m["sot1a"]) >= 6)),
        ("1H Corners >= 5", lambda m: (m["c1h"] is not None and m["c1a"] is not None and (m["c1h"] + m["c1a"]) >= 5)),
        ("1H Corners >= 7", lambda m: (m["c1h"] is not None and m["c1a"] is not None and (m["c1h"] + m["c1a"]) >= 7)),
        ("1H xG >= 1.0", lambda m: (m["xg1h"] is not None and m["xg1a"] is not None and (m["xg1h"] + m["xg1a"]) >= 1.0)),
        ("1H xG >= 1.5", lambda m: (m["xg1h"] is not None and m["xg1a"] is not None and (m["xg1h"] + m["xg1a"]) >= 1.5)),
        ("1H SOT>=4 & C>=5", lambda m: (m["sot1h"] is not None and m["sot1a"] is not None and m["c1h"] is not None and m["c1a"] is not None and (m["sot1h"]+m["sot1a"])>=4 and (m["c1h"]+m["c1a"])>=5)),
        ("1H Sh>=12 & SOT>=4", lambda m: (m["sh1"] is not None and m["sa1"] is not None and m["sot1h"] is not None and m["sot1a"] is not None and (m["sh1"]+m["sa1"])>=12 and (m["sot1h"]+m["sot1a"])>=4)),
    ]:
        o = [m for m in ht00 if m["ts"] < SPLIT_TS and cond(m)]
        n = [m for m in ht00 if m["ts"] >= SPLIT_TS and cond(m)]
        lines.append(
            f"  {label:20} | O0.5 OLD {pct(sum(m['g2']>=1 for m in o), len(o))} "
            f"NEW {pct(sum(m['g2']>=1 for m in n), len(n))} | "
            f"O1.5 NEW {pct(sum(m['g2']>=2 for m in n), len(n))}"
        )

    # --- C) LIVE HALFTIME 1-GOAL (1-0 or 0-1) -> 2H Over 0.5 / 2H Over 1.5 (= 2H HSH!) ---
    ht1 = [m for m in ms if m["g1"] == 1]
    lines.append(f"\n== C) LIVE HALFTIME 1-GOAL ({len(ht1)} matches) -> 2H Over 0.5 & 2H Over 1.5 (= 2H HSH) ==")
    for label, cond in [
        ("ALL HT 1-goal", lambda m: True),
        ("1H Shots >= 14", lambda m: (m["sh1"] is not None and m["sa1"] is not None and (m["sh1"]+m["sa1"]) >= 14)),
        ("1H SOT >= 6", lambda m: (m["sot1h"] is not None and m["sot1a"] is not None and (m["sot1h"]+m["sot1a"]) >= 6)),
        ("1H xG >= 1.5", lambda m: (m["xg1h"] is not None and m["xg1a"] is not None and (m["xg1h"]+m["xg1a"]) >= 1.5)),
    ]:
        o = [m for m in ht1 if m["ts"] < SPLIT_TS and cond(m)]
        n = [m for m in ht1 if m["ts"] >= SPLIT_TS and cond(m)]
        lines.append(
            f"  {label:20} | O0.5 OLD {pct(sum(m['g2']>=1 for m in o), len(o))} "
            f"NEW {pct(sum(m['g2']>=1 for m in n), len(n))} | "
            f"O1.5 (=HSH) NEW {pct(sum(m['g2']>=2 for m in n), len(n))}"
        )

    rep = "\n".join(lines)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(rep, encoding="utf-8")
    print(rep)
    print(f"\nSaved -> {REPORT_PATH}")


if __name__ == "__main__":
    main()
