"""Calibration test of the fb_stats_picks model on this season's finished matches (Sportradar).

Walk each league forward in date order. For every match where both teams already have >= 6 earlier matches in
that league, predict P(over L) for the usual SportyBet lines with ONLY the earlier matches (last 10), and record
whether it went over.  Then: when the model said 70-80% / 80-90% / 90%+, how often did it actually happen?
No historical SportyBet odds exist, so this tests the model itself: if its 75% really happens ~75%, a SportyBet
price implying 60% is a genuine edge.

  python fb_calib.py
"""
import collections, json, statistics
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fb_stats_picks import sr, match_stats, p_over, SRK

HERE = Path(__file__).parent
SEASONS = {}  # filled from the stats feed: league name -> season id
LINES = {  # (stat, period, who): lines to test
    ("corners", "ft", "tot"): [7.5, 8.5, 9.5, 10.5, 11.5, 12.5], ("corners", "ft", "home"): [2.5, 3.5, 4.5, 5.5, 6.5],
    ("corners", "ft", "away"): [2.5, 3.5, 4.5, 5.5, 6.5], ("corners", "h1", "tot"): [3.5, 4.5, 5.5],
    ("sot", "ft", "tot"): [5.5, 6.5, 7.5, 8.5, 9.5, 10.5], ("sot", "ft", "home"): [2.5, 3.5, 4.5, 5.5],
    ("sot", "ft", "away"): [2.5, 3.5, 4.5, 5.5], ("cards", "ft", "tot"): [2.5, 3.5, 4.5, 5.5, 6.5],
    ("cards", "ft", "home"): [0.5, 1.5, 2.5, 3.5], ("cards", "ft", "away"): [0.5, 1.5, 2.5, 3.5],
    ("goalkicks", "ft", "tot"): [11.5, 13.5, 15.5, 17.5], ("throwins", "ft", "tot"): [32.5, 35.5, 38.5, 41.5],
    ("fouls", "ft", "tot"): [18.5, 20.5, 22.5, 24.5, 26.5], ("offsides", "ft", "tot"): [1.5, 2.5, 3.5, 4.5],
    ("goals", "ft", "tot"): [1.5, 2.5, 3.5], ("goals", "ft", "home"): [0.5, 1.5, 2.5], ("goals", "ft", "away"): [0.5, 1.5, 2.5],
    ("goals", "h1", "tot"): [0.5, 1.5],
}


def season_matches(sid):
    d = sr(f"stats_season_fixtures2/{sid}/1", 12 * 3600)
    ms = ((d or {}).get("data") or {}).get("matches") or []
    return sorted([m for m in ms if (m.get("result") or {}).get("home") is not None and not m.get("canceled")],
                  key=lambda m: m["time"]["uts"])


def main():
    import sys
    sids = [int(x) for x in sys.argv[1:]]
    recs = collections.defaultdict(list)  # (stat, per, who) -> [(p_model, won)]
    for sid in sids:
        ms = season_matches(sid)
        with ThreadPoolExecutor(8) as ex:
            stats = list(ex.map(lambda m: match_stats(m["_id"]), ms))
        hist = collections.defaultdict(list)  # uid -> rows (for, against) like team_history
        n = 0
        for m, s in zip(ms, stats):
            h, a = m["teams"]["home"]["uid"], m["teams"]["away"]["uid"]
            res = m["result"]
            s = dict(s or {})
            g = {"ft": (res["home"], res["away"])}
            p1 = (m.get("periods") or {}).get("p1") or {}
            if p1.get("home") is not None:
                g["h1"] = (p1["home"], p1["away"])
            s["goals"] = g
            H, A = hist[h][-10:], hist[a][-10:]
            if len(H) >= 6 and len(A) >= 6:
                n += 1
                for (st, per, who), lines in LINES.items():
                    if st not in s or per not in s[st]:
                        continue
                    hv, av = s[st][per]
                    actual = hv + av if who == "tot" else (hv if who == "home" else av)
                    from fb_stats_picks import model
                    r = model(H, A, st, per, who)
                    if not r:
                        continue
                    for L in lines:
                        p = p_over(L, r[0], r[1], st == "goals")
                        recs[(st, per, who)].append((p, actual > L))
                        recs[(st, per, who)].append((1 - p, actual < L))
            hist[h].append({k: {pp: (v[0], v[1]) for pp, v in pv.items()} for k, pv in s.items()})
            hist[a].append({k: {pp: (v[1], v[0]) for pp, v in pv.items()} for k, pv in s.items()})
        print(f"season {sid}: {len(ms)} finished, {n} predicted")
    out = []
    for key, R in sorted(recs.items()):
        parts = []
        for lo, hi in ((0.60, 0.70), (0.70, 0.80), (0.80, 0.90), (0.90, 1.01)):
            S = [w for p, w in R if lo <= p < hi]
            P = [p for p, w in R if lo <= p < hi]
            if len(S) >= 30:
                parts.append(f"said {lo:.0%}-{min(hi, 1):.0%}: {sum(S) / len(S):.0%} happened (n={len(S)}, avg said {statistics.mean(P):.0%})")
        out.append(f"{'/'.join(key):<22} " + " | ".join(parts))
    txt = "\n".join(out)
    print(txt)
    (HERE / "reports" / "fb_calib.txt").write_text(txt, encoding="utf-8")


if __name__ == "__main__":
    main()
