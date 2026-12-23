"""Backtest of FootyStats' own pre-match predictions for "Highest Scoring Half = 2nd half" (2H goals > 1H goals),
then of a model that combines every pre-match signal FootyStats publishes (user request 2026-12-23: "these sites will
have been predicting it - backtest how they have done, then build a methodology that produces results").

Data: tracking/footystats/csv/*.csv (22 leagues x 5 seasons). Every input column is FootyStats' PRE-MATCH value
(names end in pre_match / Pre-Match, plus the bookmaker odds), so nothing is known only after kick-off.
Split by date: TRAIN before 2025-07-01, TEST from 2025-07-01 (the model is fitted on TRAIN only).
SportyBet's "2nd half" price is ~2.10 (median of the archive; range 1.87-2.30): break-even 47.6%, 46.8% with the
multibet bonus. Base rate is ~44-45%.

  python fs_hsh_bt.py      -> reports/fs_hsh_bt.txt
"""
import glob, os
import numpy as np, pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import HistGradientBoostingClassifier

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "reports", "fs_hsh_bt.txt")
SPLIT = pd.Timestamp("2025-07-01").timestamp()
PRE = ["Pre-Match PPG (Home)", "Pre-Match PPG (Away)", "Home Team Pre-Match xG", "Away Team Pre-Match xG",
       "average_goals_per_match_pre_match", "btts_percentage_pre_match", "over_15_percentage_pre_match",
       "over_25_percentage_pre_match", "over_35_percentage_pre_match", "over_45_percentage_pre_match",
       "over_15_HT_FHG_percentage_pre_match", "over_05_HT_FHG_percentage_pre_match",
       "over_15_2HG_percentage_pre_match", "over_05_2HG_percentage_pre_match",
       "average_corners_per_match_pre_match", "average_cards_per_match_pre_match",
       "odds_ft_home_team_win", "odds_ft_draw", "odds_ft_away_team_win", "odds_ft_over15", "odds_ft_over25",
       "odds_ft_over35", "odds_ft_over45", "odds_btts_yes", "odds_btts_no"]
L = []


def say(s=""):
    print(s); L.append(s)


def load():
    fr = []
    for f in glob.glob(os.path.join(HERE, "..", "tracking", "footystats", "csv", "*.csv")):
        try:
            d = pd.read_csv(f)
        except Exception:
            continue
        if "over_05_2HG_percentage_pre_match" not in d:
            continue
        d["league"] = os.path.basename(f).split("-matches-")[0]
        fr.append(d)
    d = pd.concat(fr, ignore_index=True)
    d = d[d["status"] == "complete"].copy()
    d["g1"] = d["home_team_goal_count_half_time"] + d["away_team_goal_count_half_time"]
    d["g2"] = d["total_goal_count"] - d["g1"]
    d = d[(d["g2"] >= 0) & d["g1"].notna()]
    for c in PRE:
        d[c] = pd.to_numeric(d[c], errors="coerce")
    # early-season rows have no history (pre-match percentages 0) and rows with no odds are dropped
    d = d[(d["over_05_2HG_percentage_pre_match"] > 0) & (d["over_05_HT_FHG_percentage_pre_match"] > 0) & (d["odds_ft_over25"] > 1)]
    d = d.drop_duplicates(["timestamp", "home_team_name", "away_team_name"])
    d["y"] = (d["g2"] > d["g1"]).astype(int)
    d["test"] = d["timestamp"] >= SPLIT
    # derived pre-match signals
    d["fs_2h_minus_1h_05"] = d["over_05_2HG_percentage_pre_match"] - d["over_05_HT_FHG_percentage_pre_match"]
    d["fs_2h_minus_1h_15"] = d["over_15_2HG_percentage_pre_match"] - d["over_15_HT_FHG_percentage_pre_match"]
    imp = 1 / d["odds_ft_home_team_win"] + 1 / d["odds_ft_draw"] + 1 / d["odds_ft_away_team_win"]
    d["p_draw"] = (1 / d["odds_ft_draw"]) / imp
    d["p_fav"] = np.maximum(1 / d["odds_ft_home_team_win"], 1 / d["odds_ft_away_team_win"]) / imp
    d["p_o25"] = 1 / d["odds_ft_over25"]
    d["xg_sum"] = d["Home Team Pre-Match xG"] + d["Away Team Pre-Match xG"]
    return d


def band_table(d, col, edges, title):
    say(f"\n== {title} ==")
    say(f"  {'band':<16}{'TRAIN 2H>1H':>18}{'TEST 2H>1H':>18}")
    for lo, hi in zip(edges[:-1], edges[1:]):
        a = d[(~d.test) & (d[col] >= lo) & (d[col] < hi)]; b = d[d.test & (d[col] >= lo) & (d[col] < hi)]
        f = lambda x: f"{x.y.mean():6.1%} (n={len(x):5})" if len(x) else "      -"
        say(f"  [{lo:>6g},{hi:>6g})  {f(a):>18}{f(b):>18}")


def main():
    d = load()
    tr, te = d[~d.test], d[d.test]
    say(f"FootyStats 2nd-half-highest backtest | {len(d)} games with pre-match data, {d.league.nunique()} leagues"
        f" | TRAIN {len(tr)} (< 2025-07-01) | TEST {len(te)}")
    say(f"Base rate 2H > 1H: TRAIN {tr.y.mean():.1%} | TEST {te.y.mean():.1%} | 1H > 2H {(d.g1 > d.g2).mean():.1%} | equal {(d.g1 == d.g2).mean():.1%}")
    say("Break-even at SportyBet 2.10: 47.6% (46.8% with multibet bonus)")

    # 1) FootyStats' own published numbers
    band_table(d, "over_05_2HG_percentage_pre_match", [0, 60, 70, 80, 90, 101], "FootyStats '2H Over 0.5 %' (their prediction)")
    band_table(d, "fs_2h_minus_1h_05", [-100, -10, 0, 10, 20, 30, 101], "FootyStats 2H% minus 1H% (Over 0.5): their implied 'which half'")
    band_table(d, "fs_2h_minus_1h_15", [-100, 0, 10, 20, 30, 40, 101], "FootyStats 2H% minus 1H% (Over 1.5)")
    band_table(d, "xg_sum", [0, 2, 2.5, 3, 3.5, 99], "FootyStats pre-match xG (both teams)")
    band_table(d, "p_draw", [0, .2, .22, .25, .28, .31, 1], "Bookmaker draw chance (devigged)")
    band_table(d, "p_o25", [0, .45, .5, .55, .6, .65, .7, 1], "Bookmaker Over 2.5 chance (1/odds)")

    # 2) a model that combines every pre-match signal, fitted on TRAIN only, judged on TEST
    X = PRE + ["fs_2h_minus_1h_05", "fs_2h_minus_1h_15", "p_draw", "p_fav", "p_o25", "xg_sum"]
    for name, mdl in [("logistic", LogisticRegression(max_iter=3000, C=0.3)),
                      ("boosted trees", HistGradientBoostingClassifier(max_iter=200, learning_rate=0.04, max_leaf_nodes=15, min_samples_leaf=200))]:
        Xtr, Xte = tr[X].fillna(tr[X].median()), te[X].fillna(tr[X].median())
        if name == "logistic":
            mu, sd = Xtr.mean(), Xtr.std().replace(0, 1)
            Xtr, Xte = (Xtr - mu) / sd, (Xte - mu) / sd
        mdl.fit(Xtr, tr.y)
        p = mdl.predict_proba(Xte)[:, 1]
        t = te.assign(p=p)
        say(f"\n== Model ({name}) fitted on TRAIN, judged on TEST ({len(t)} games) ==")
        say(f"  predicted chance band   real 2H>1H        (break-even 47.6% at 2.10)")
        for lo, hi in [(0, .40), (.40, .44), (.44, .47), (.47, .50), (.50, .53), (.53, 1)]:
            s = t[(t.p >= lo) & (t.p < hi)]
            say(f"  [{lo:.2f},{hi:.2f})             {s.y.mean() if len(s) else 0:6.1%} (n={len(s):5})")
        for q in (0.9, 0.95, 0.98):
            s = t[t.p >= t.p.quantile(q)]
            say(f"  top {100 - q * 100:.0f}% of games by model: {s.y.mean():.1%} (n={len(s)}) | value at 2.10 = {s.y.mean() * 2.10:.3f}")
    # 3) same check for 2H Over 0.5 (the Tier 1 candidate market)
    d["y2"] = (d.g2 >= 1).astype(int)
    say("\n== FootyStats '2H Over 0.5 %' vs real 2H Over 0.5 (calibration) ==")
    for lo, hi in [(0, 70), (70, 80), (80, 90), (90, 101)]:
        a = d[(~d.test) & (d.over_05_2HG_percentage_pre_match >= lo) & (d.over_05_2HG_percentage_pre_match < hi)]
        b = d[d.test & (d.over_05_2HG_percentage_pre_match >= lo) & (d.over_05_2HG_percentage_pre_match < hi)]
        say(f"  FootyStats says [{lo},{hi})%: real TRAIN {a.y2.mean():.1%} (n={len(a)}) | TEST {b.y2.mean():.1%} (n={len(b)})")
    open(OUT, "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("saved", OUT)


if __name__ == "__main__":
    main()
