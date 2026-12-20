"""Football stat model v2: adds TEAM STRENGTH (goal-difference gap) to the plain averages.

For every (stat, period, side) fit, on this season's replay data (Sportradar, ~25 leagues):
   value = b0 + b1*team_for_avg + b2*opp_against_avg + b3*(team_GD_avg - opp_GD_avg)      (last 10 matches before kick-off)
Train on the earlier half of each league's matches, TEST on the later half:
   - calibration of P(over line) on test,  - how much better than the plain average (v1) it predicts.
Saves coefficients + residual spread to reports/fb_model2.json for fb_stats_picks.py.

  python fb_model2.py <season ids...>
"""
import collections, json, math, statistics, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from fb_calib import season_matches, LINES
from fb_stats_picks import match_stats, Phi

HERE = Path(__file__).parent
STATS = ["corners", "sot", "cards", "goalkicks", "throwins", "fouls", "offsides", "goals"]


def rows_for(sids):
    out = []  # (t_index_fraction, stat, per, side, features, actual, v1_pred)
    for sid in sids:
        ms = season_matches(sid)
        with ThreadPoolExecutor(8) as ex:
            stats = list(ex.map(lambda m: match_stats(m["_id"]), ms))
        hist = collections.defaultdict(list)
        for i, (m, s) in enumerate(zip(ms, stats)):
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
                gd = lambda R: statistics.mean(r["goals"]["ft"][0] - r["goals"]["ft"][1] for r in R)
                sg = gd(H) - gd(A)
                for st in STATS:
                    for per in ("ft", "h1"):
                        if st not in s or per not in s[st]:
                            continue
                        def avg(R, k):
                            v = [r[st][per][k] for r in R if st in r and per in r[st]]
                            return statistics.mean(v) if len(v) >= 5 else None
                        hf, ha, af, aa = avg(H, 0), avg(H, 1), avg(A, 0), avg(A, 1)
                        if None in (hf, ha, af, aa):
                            continue
                        hv, av = s[st][per]
                        out.append((i / len(ms), st, per, "home", [hf, aa, sg], hv, (hf + aa) / 2))
                        out.append((i / len(ms), st, per, "away", [af, ha, -sg], av, (af + ha) / 2))
            hist[h].append({k: {pp: (v[0], v[1]) for pp, v in pv.items()} for k, pv in s.items()})
            hist[a].append({k: {pp: (v[1], v[0]) for pp, v in pv.items()} for k, pv in s.items()})
    return out


def main():
    sids = [int(x) for x in sys.argv[1:]]
    R = rows_for(sids)
    model, report = {}, []
    for st in STATS:
        for per in ("ft", "h1"):
            for side in ("home", "away"):
                D = [r for r in R if r[1] == st and r[2] == per and r[3] == side]
                tr = [r for r in D if r[0] < 0.6]; te = [r for r in D if r[0] >= 0.6]
                if len(tr) < 300 or len(te) < 100:
                    continue
                X = np.array([[1] + r[4] for r in tr]); y = np.array([r[5] for r in tr])
                b, *_ = np.linalg.lstsq(X, y, rcond=None)
                res = y - X @ b
                sd = float(np.std(res))
                Xt = np.array([[1] + r[4] for r in te]); yt = np.array([r[5] for r in te])
                p2 = Xt @ b; p1 = np.array([r[6] for r in te])
                mae2, mae1 = float(np.mean(np.abs(yt - p2))), float(np.mean(np.abs(yt - p1)))
                model[f"{st}/{per}/{side}"] = {"b": [float(x) for x in b], "sd": sd}
                report.append(f"{st:<10}{per:<3}{side:<5} n={len(D):5d}  coef for {b[1]:+.2f} opp-against {b[2]:+.2f} strength {b[3]:+.2f} | "
                              f"TEST error: plain avg {mae1:.2f} -> v2 {mae2:.2f} ({(mae1 - mae2) / mae1:+.0%})")
    # calibration of v2 on TEST at the usual lines (team-level lines + totals = home+away)
    cal = collections.defaultdict(list)
    byk = collections.defaultdict(dict)
    for r in R:
        if r[0] >= 0.6:
            byk[(r[0], r[1], r[2])][r[3]] = r
    for (t, st, per), d in byk.items():
        for side in ("home", "away"):
            k = f"{st}/{per}/{side}"
            if side not in d or k not in model:
                continue
            m = model[k]; r = d[side]
            mu = m["b"][0] + sum(c * x for c, x in zip(m["b"][1:], r[4]))
            for L in LINES.get((st, per, side), []):
                p = (1 - sum(math.exp(-max(mu, .05)) * max(mu, .05) ** i / math.factorial(i) for i in range(int(L) + 1))) if st == "goals" \
                    else 1 - Phi((L - mu) / m["sd"])
                cal[k].append((p, r[5] > L)); cal[k].append((1 - p, r[5] < L))
        if "home" in d and "away" in d and f"{st}/{per}/home" in model and f"{st}/{per}/away" in model:
            mh, ma = model[f"{st}/{per}/home"], model[f"{st}/{per}/away"]
            mu = sum(m["b"][0] + sum(c * x for c, x in zip(m["b"][1:], d[s][4])) for m, s in ((mh, "home"), (ma, "away")))
            sd = math.sqrt(mh["sd"] ** 2 + ma["sd"] ** 2)
            tot = d["home"][5] + d["away"][5]
            for L in LINES.get((st, per, "tot"), []):
                p = (1 - sum(math.exp(-mu) * mu ** i / math.factorial(i) for i in range(int(L) + 1))) if st == "goals" else 1 - Phi((L - mu) / sd)
                cal[f"{st}/{per}/tot"].append((p, tot > L)); cal[f"{st}/{per}/tot"].append((1 - p, tot < L))
    report.append("\nTEST calibration (later 40% of each league's matches, never used in fitting):")
    calib_lines = []
    for k, C in sorted(cal.items()):
        parts = []
        for lo, hi in ((0.60, 0.70), (0.70, 0.80), (0.80, 0.90), (0.90, 1.01)):
            S = [w for p, w in C if lo <= p < hi]; P = [p for p, w in C if lo <= p < hi]
            if len(S) >= 30:
                parts.append(f"said {lo:.0%}-{min(hi, 1):.0%}: {sum(S) / len(S):.0%} happened (n={len(S)}, avg said {statistics.mean(P):.0%})")
        calib_lines.append(f"{k:<22} " + " | ".join(parts))
    report += calib_lines
    txt = "\n".join(report)
    print(txt)
    (HERE / "reports" / "fb_model2.txt").write_text(txt, encoding="utf-8")
    (HERE / "reports" / "fb_model2_calib.txt").write_text("\n".join(calib_lines), encoding="utf-8")
    (HERE / "reports" / "fb_model2.json").write_text(json.dumps(model, indent=1))


if __name__ == "__main__":
    main()
