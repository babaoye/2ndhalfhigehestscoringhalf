"""Do serve / return stats (TennisMyLife) sharpen our tennis total-games legs?

SportyBet check first (live, 2026-12-20, + tracking/SPORTYBET_MARKETS.md): it offers NO aces, double-fault or
break-point markets for tennis, so the stats can only help the games markets we already use:
  189 Total games, 190/191 player total games, 204 1st set - total games.

Data: tracking/tdata/tml/{YYYY}.csv (ATP tour) + {YYYY}_challenger.csv, 2018-2026: score + per-match serve stats
(aces, double faults, serve points, 1st/2nd serve points won, service games, break points faced/saved).
Men only (TennisMyLife has no WTA), best of 3, completed matches (no RET / W/O / DEF).
Players are keyed by TennisMyLife player id. Order = tournament date, then round, then match number, so every
feature uses ONLY matches played before (no same-tournament look-ahead).

Per player, last 15 completed best-of-3 matches (need >= 6):
  BASE  = the existing tennis_model.py / tennis_backtest.py features: avg games won, lost, total, game difference.
  SERVE = BASE + hold %, break % (return games won), serve points won %, return points won %, ace rate, double-fault
          rate (from the same last 15 matches that have stats; need >= 6) + |dominance gap| (spw+rpw difference).
Linear model per target, predictive distribution = mean + empirical training residuals (same method as now).
Fit on 2018-2022 (2018 is mostly warm-up history). Out of sample = 2023-2026 (same TEST start as tennis_backtest.py);
TEST2 = 2025-2026 (the later half of the out-of-sample years, used as the 'TEST also' check of the pass rule).

Pass rule (project): Tier 1 = from a band upward every band wins >= 82% with n >= 200 (2023-2026), and TEST2 of those
bands pooled (n >= 100) wins >= 82%. Tier 2 = the same at 78%. A top band with n < 200 is pooled into the band below.

  python tennis_serve_test.py        -> prints + reports/tennis_serve_calib.json
"""
import bisect, collections, json, math, re, zlib
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).parent
TML = HERE.parent / "tracking" / "tdata" / "tml"
FIT_TO, OOS_FROM, TEST2_FROM = 2022, 2023, 2025
LINES = {"tot": [18.5, 19.5, 20.5, 21.5, 22.5, 23.5, 24.5], "home": [8.5, 9.5, 10.5, 11.5, 12.5, 13.5],
         "away": [8.5, 9.5, 10.5, 11.5, 12.5, 13.5], "set1": [7.5, 8.5, 9.5, 10.5, 11.5, 12.5]}
NAMES = {"tot": "match games", "home": "player games", "away": "player games", "set1": "1st set games"}
BANDS = ["0.70", "0.75", "0.80", "0.85", "0.90+"]
ROUND = {r: i for i, r in enumerate(["Q1", "Q2", "Q3", "Q4", "ER", "RR", "R128", "R64", "R32", "R16", "QF", "SF", "BR", "F"])}
STATS = ["ace", "df", "svpt", "1stIn", "1stWon", "2ndWon", "SvGms", "bpSaved", "bpFaced"]


def load():
    fr = []
    for f in sorted(TML.glob("20*.csv")):
        d = pd.read_csv(f, low_memory=False)
        d["lvl"] = "CH" if "challenger" in f.name else "ATP"
        fr.append(d)
    d = pd.concat(fr, ignore_index=True)
    d["rk"] = d["round"].map(ROUND).fillna(5)
    d = d.sort_values(["tourney_date", "tourney_id", "rk", "match_num"], kind="stable")
    out, skipped = [], collections.Counter()
    for r in d.itertuples(index=False):
        sc = str(r.score or "")
        sets = [(int(a), int(b)) for a, b in re.findall(r"(\d+)-(\d+)(?:\(\d+\))?", sc)]
        if r.best_of != 3:
            skipped["best of 5"] += 1; continue
        if not sets or re.search(r"RET|W/O|DEF|ABD|unfinished|Def", sc, re.I):
            skipped["not completed"] += 1; continue
        if len(sets) < 2 or any(max(a, b) < 6 for a, b in sets):
            skipped["odd score"] += 1; continue
        st = None
        vals = [getattr(r, f"w_{k}") for k in STATS] + [getattr(r, f"l_{k}") for k in STATS]
        if not any(pd.isna(v) for v in vals) and r.w_svpt > 0 and r.l_svpt > 0 and r.w_SvGms > 0 and r.l_SvGms > 0:
            st = (dict(zip(STATS, vals[:9])), dict(zip(STATS, vals[9:])))
        out.append({"y": int(str(r.tourney_date)[:4]), "lvl": r.lvl, "w": r.winner_id, "l": r.loser_id, "sets": sets, "st": st,
                    "key": (r.tourney_id, r.match_num)})
    return out, skipped


def row_for(m, winner):
    """one player's line for the history: games for/against + serve/return counts."""
    gw = sum(a for a, b in m["sets"]); gl = sum(b for a, b in m["sets"])
    if not winner:
        gw, gl = gl, gw
    s = None
    if m["st"]:
        me, op = m["st"] if winner else m["st"][::-1]
        broken = me["bpFaced"] - me["bpSaved"]; brk = op["bpFaced"] - op["bpSaved"]
        s = {"svg": me["SvGms"], "held": me["SvGms"] - broken, "rg": op["SvGms"], "brk": brk,
             "svpt": me["svpt"], "spw": me["1stWon"] + me["2ndWon"], "rpt": op["svpt"], "rpw": op["svpt"] - op["1stWon"] - op["2ndWon"],
             "ace": me["ace"], "df": me["df"]}
    return (gw, gl, s)


def feats(R):
    R = R[-15:]
    if len(R) < 6:
        return None
    gw = np.mean([r[0] for r in R]); gl = np.mean([r[1] for r in R])
    base = (gw, gl, gw + gl, gw - gl)
    S = [r[2] for r in R if r[2]]
    if len(S) < 6:
        return base, None
    t = lambda k: sum(s[k] for s in S)
    hold, brk = t("held") / t("svg"), t("brk") / t("rg")
    spw, rpw = t("spw") / t("svpt"), t("rpw") / t("rpt")
    return base, (hold, brk, spw, rpw, t("ace") / t("svpt"), t("df") / t("svpt"))


def X_for(fa, fb):
    (a, sa), (b, sb) = fa, fb
    X = {"BASE": {"home": [1, a[0], b[1], a[3] - b[3]], "away": [1, b[0], a[1], b[3] - a[3]],
                  "tot": [1, a[2], b[2], abs(a[3] - b[3])]}}
    X["BASE"]["set1"] = X["BASE"]["tot"]
    if sa and sb:
        gap = abs((sa[2] + sa[3]) - (sb[2] + sb[3]))
        X["SERVE"] = {"home": X["BASE"]["home"] + [sa[0], sa[1], sb[0], sb[1], sa[2], sa[3], sb[2], sb[3], sa[4], sb[5]],
                      "away": X["BASE"]["away"] + [sb[0], sb[1], sa[0], sa[1], sb[2], sb[3], sa[2], sa[3], sb[4], sa[5]],
                      "tot": X["BASE"]["tot"] + [sa[0] + sb[0], sa[1] + sb[1], sa[4] + sb[4], sa[5] + sb[5], gap, gap * gap]}
        X["SERVE"]["set1"] = X["SERVE"]["tot"]
    return X


def band(p):
    return "0.90+" if p >= .90 else f"{math.floor(p * 20) / 20:.2f}"


def tier_from(C, kind, level):
    A, T = C.get(kind, {}), C.get(kind + " TEST2", {})
    for i, b in enumerate(BANDS):
        up = [x for x in BANDS[i:] if A.get(x)]
        if not up or A[up[0]][1] < 200:
            continue
        # a top band with n < 200 is too small to judge alone: it is pooled into the band below it (never dropped)
        groups = []
        for x in up:
            if groups and A[x][1] < 200:
                groups[-1] = [groups[-1][0] + A[x][0], groups[-1][1] + A[x][1]]
            else:
                groups.append(list(A[x]))
        if not all(n >= 200 and w / n >= level for w, n in groups):
            continue
        tw, tn = sum(T.get(x, [0, 0])[0] for x in up), sum(T.get(x, [0, 0])[1] for x in up)
        aw, an = sum(A[x][0] for x in up), sum(A[x][1] for x in up)
        return {"from": b, "legs": an, "won": round(aw / an, 4), "test_legs": tn,
                "test_won": round(tw / tn, 4) if tn else None, "pass": tn >= 100 and tw / tn >= level}
    return None


def main():
    M, skipped = load()
    print(f"{len(M)} completed best-of-3 matches (ATP tour + Challenger) 2018-2026; skipped {dict(skipped)}")
    print(f"  with full serve stats: {sum(1 for m in M if m['st'])} ({sum(1 for m in M if m['st']) / len(M):.1%})")
    # stat sanity: hold % = (SvGms - breaks) / SvGms must sit in [0,1]; games won must equal holds + breaks (+/- tiebreak sets)
    ok = bad = 0
    for m in M:
        if m["st"]:
            w, l = m["st"]
            games_w = (w["SvGms"] - (w["bpFaced"] - w["bpSaved"])) + (l["bpFaced"] - l["bpSaved"])
            tb = sum(1 for a, b in m["sets"] if a == 7 and b == 6)
            real = sum(a for a, b in m["sets"])
            ok += abs(games_w + tb - real) <= 0; bad += abs(games_w + tb - real) > 0
    print(f"  check: winner's holds + breaks (+ tiebreak sets won) == games won in {ok / (ok + bad):.1%} of matches with stats")
    hist = collections.defaultdict(list)
    rows = []
    for m in M:
        fa, fb = feats(hist[m["w"]]), feats(hist[m["l"]])
        gw = sum(a for a, b in m["sets"]); gl = sum(b for a, b in m["sets"]); s1 = sum(m["sets"][0])
        if fa and fb:
            if zlib.crc32(str(m["key"]).encode()) % 2:  # random home/away so the winner isn't always first
                rows.append((m, X_for(fa, fb), {"home": gw, "away": gl, "tot": gw + gl, "set1": s1}))
            else:
                rows.append((m, X_for(fb, fa), {"home": gl, "away": gw, "tot": gw + gl, "set1": s1}))
        hist[m["w"]].append(row_for(m, True)); hist[m["l"]].append(row_for(m, False))
    # compare on the SAME matches: both players need serve history
    rows = [r for r in rows if "SERVE" in r[1]]
    tr = [r for r in rows if r[0]["y"] <= FIT_TO]; te = [r for r in rows if r[0]["y"] >= OOS_FROM]
    print(f"{len(rows)} matches where both players have >= 6 prior matches with stats: {len(tr)} fit (2018-2022) / {len(te)} out of sample (2023-2026)")
    out = {"skipped": dict(skipped), "n_fit": len(tr), "n_oos": len(te), "models": {}}
    for name in ("BASE", "SERVE"):
        C = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0]))
        info = {}
        for k in ("home", "away", "tot", "set1"):
            X = np.array([r[1][name][k] for r in tr]); y = np.array([r[2][k] for r in tr])
            b, *_ = np.linalg.lstsq(X, y, rcond=None)
            res = sorted(float(v) for v in y - X @ b)
            Xt = np.array([r[1][name][k] for r in te]); yt = np.array([r[2][k] for r in te])
            info[k] = {"coef": [round(float(v), 4) for v in b], "mae_oos": round(float(np.mean(np.abs(yt - Xt @ b))), 4)}
            br = [0.0, 0]
            for r, mu in zip(te, Xt @ b):
                for L in LINES[k]:
                    po = 1 - bisect.bisect_right(res, L - mu) / len(res)
                    br[0] += (po - (r[2][k] > L)) ** 2; br[1] += 1
                    kind_k = "player games" if k in ("home", "away") else NAMES[k]
                    for sel, p, won in (("Over", po, r[2][k] > L), ("Under", 1 - po, r[2][k] < L)):
                        if p < 0.70:
                            continue
                        C[f"{kind_k} {sel}"][band(p)][0] += won; C[f"{kind_k} {sel}"][band(p)][1] += 1
                        if r[0]["y"] >= TEST2_FROM:
                            C[f"{kind_k} {sel} TEST2"][band(p)][0] += won; C[f"{kind_k} {sel} TEST2"][band(p)][1] += 1
                        ln = f"{kind_k} {sel} line {L}"
                        C[ln][band(p)][0] += won; C[ln][band(p)][1] += 1
                        if r[0]["y"] >= TEST2_FROM:
                            C[ln + " TEST2"][band(p)][0] += won; C[ln + " TEST2"][band(p)][1] += 1
                        lv = f"{kind_k} {sel} [{r[0]['lvl']}]"
                        C[lv][band(p)][0] += won; C[lv][band(p)][1] += 1
            info[k]["brier_over_oos"] = round(br[0] / br[1], 5)
        C = {k: dict(v) for k, v in C.items()}
        kinds = [f"{n} {s}" for n in ("player games", "match games", "1st set games") for s in ("Over", "Under")]
        out["models"][name] = {"fit": info, "calib": C,
                               "tiers": {k: {"T1": tier_from(C, k, .82), "T2": tier_from(C, k, .78)} for k in kinds}}
    print("\n=== Out-of-sample 2023-2026: real win rate by model band (T = 2025-2026 part)")
    for k in ("player games Over", "player games Under", "match games Over", "match games Under", "1st set games Over", "1st set games Under"):
        print(f"\n{k}")
        for name in ("BASE", "SERVE"):
            C = out["models"][name]["calib"]
            cells = []
            for b in BANDS:
                w, n = C.get(k, {}).get(b, [0, 0]); tw, tn = C.get(k + " TEST2", {}).get(b, [0, 0])
                if n:
                    cells.append(f"{b} {w / n:5.1%} n={n:<5}" + (f" T {tw / tn:4.0%}/{tn:<4}" if tn else ""))
            t1, t2 = out["models"][name]["tiers"][k]["T1"], out["models"][name]["tiers"][k]["T2"]
            print(f"  {name:<5} " + " | ".join(cells))
            fmt = lambda t: (f"from {t['from']}: {t['legs']} legs win {t['won']:.1%}, TEST2 {t['test_legs']} win "
                             f"{(t['test_won'] or 0):.1%} -> {'PASS' if t['pass'] else 'TEST2 fails/too small'}") if t else "none"
            print(f"        Tier 1: {fmt(t1)}\n        Tier 2: {fmt(t2)}")
    print("\n=== Which lines the 80%+ legs come from (out of sample; base rate = how often that side won in ALL matches)")
    for k, L in (("set1", 7.5), ("set1", 8.5), ("set1", 12.5), ("set1", 11.5), ("tot", 18.5), ("tot", 19.5), ("home", 8.5), ("away", 8.5)):
        over = np.mean([r[2][k] > L for r in te])
        for sel in ("Over", "Under"):
            kk = f"{'player games' if k in ('home', 'away') else NAMES[k]} {sel} line {L}"
            cells = []
            for name in ("BASE", "SERVE"):
                D = out["models"][name]["calib"].get(kk, {})
                w = sum(D.get(b, [0, 0])[0] for b in ("0.80", "0.85", "0.90+")); n = sum(D.get(b, [0, 0])[1] for b in ("0.80", "0.85", "0.90+"))
                cells.append(f"{name} 80%+: {n:6d} legs" + (f" win {w / n:5.1%}" if n else ""))
            print(f"  {kk:<32} base rate {over if sel == 'Over' else 1 - over:5.1%} | " + " | ".join(cells))
    print("\n=== Pass rule line by line (the market is booked per line, so this is what a pick would rest on)")
    for name in ("BASE", "SERVE"):
        C = out["models"][name]["calib"]
        lt = {}
        for kk in sorted(k for k in C if " line " in k and not k.endswith("TEST2")):
            t1, t2 = tier_from(C, kk, .82), tier_from(C, kk, .78)
            lt[kk] = {"T1": t1, "T2": t2}
            t = t1 if t1 and t1["pass"] else (t2 if t2 and t2["pass"] else None)
            if t:
                print(f"  {name:<5} {kk:<32} Tier {1 if t is t1 else 2} from {t['from']}: {t['legs']} legs win {t['won']:.1%}, "
                      f"2025-26 {t['test_legs']} win {t['test_won']:.1%}")
        out["models"][name]["tiers_by_line"] = lt
    print("\n=== Accuracy (out of sample): mean abs error of expected games / Brier of P(Over), lower = sharper")
    for k in ("home", "away", "tot", "set1"):
        print(f"  {NAMES[k]:<14} {k:<5} " + "  ".join(f"{n}: MAE {out['models'][n]['fit'][k]['mae_oos']:.3f} Brier {out['models'][n]['fit'][k]['brier_over_oos']:.4f}"
                                                for n in ("BASE", "SERVE")))
    (HERE / "reports" / "tennis_serve_calib.json").write_text(json.dumps(out, indent=1))
    print("\n-> reports/tennis_serve_calib.json")


if __name__ == "__main__":
    main()
