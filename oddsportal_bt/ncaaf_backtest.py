"""NCAA college football (FBS v FBS): does the FAVOURITE win? (SportyBet "Winner (incl. overtime)", plus 1st-half favourite.)

Data (free, already in tracking/ncaaf/, sportsdataverse / cfbfastR-data):
  cfbfastR-data/schedules/csv/cfb_schedules_{y}.csv   every game incl. bowls: division, points, CFBD PRE-game Elo, neutral, notes
  cfb_matchup_line/cfb_matchup_line_{y}.csv           consensus closing + opening spread (regular season; bowls missing)
  cfbfastR-data/betting/csv/cfb_line_odds.csv.gz      per-book closing spreads + moneylines 2006-2025, incl. bowls
  espn_cfb_linescores/linescores_{y}.csv(.gz)         points per quarter (1st half)
Final points include overtime (college football has no ties since 1996), which matches SportyBet's Winner incl. OT.

Models (fitted on TRAIN 2015-2022 only, scored on everything; inputs known before kick-off):
  spread : logistic on the favourite's closing spread (median over books / CFBD consensus)
  elo    : logistic on CFBD pre-game Elo difference + true home field
  comb   : spread + Elo difference + home field
Favourite = the closing-spread favourite (the side SportyBet prices short). Games without a spread are dropped.
Bands 0.70-0.75 ... 0.90+. PASS RULE: Tier 1 = every band from the threshold up wins >= 82% with n >= 200 per band and
TEST (2023-2026 pooled from the threshold, n >= 100) >= 82%; Tier 2 the same at 78%.
Market check: no-vig moneyline probability (median over books) stands in for SportyBet's `probability`; how often is the
model 0..0.15 above it, and do those cases win?

  python ncaaf_backtest.py   -> reports/ncaaf_calib.json + printed tables
"""
from __future__ import annotations

import difflib
import json
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
NC = HERE.parent / "tracking" / "ncaaf"
YEARS = range(2015, 2027)
TRAIN_END = 2022
BANDS = [0.70, 0.75, 0.80, 0.85, 0.90]


def logit_fit(X: np.ndarray, y: np.ndarray, iters=50) -> np.ndarray:
    X = np.column_stack([np.ones(len(X)), X])
    w = np.zeros(X.shape[1])
    for _ in range(iters):
        p = 1 / (1 + np.exp(-X @ w))
        g = X.T @ (y - p)
        H = (X * (p * (1 - p))[:, None]).T @ X + 1e-6 * np.eye(len(w))
        step = np.linalg.solve(H, g)
        w += step
        if np.abs(step).max() < 1e-9:
            break
    return w


def logit_pred(w, X):
    X = np.column_stack([np.ones(len(X)), X])
    return 1 / (1 + np.exp(-X @ w))


def am_to_prob(o):
    o = float(o)
    return 100 / (o + 100) if o > 0 else -o / (-o + 100)


def load_games() -> pd.DataFrame:
    # base = CFBD schedules (all games incl. bowls every year); Elo from cfbfastR-data schedules (bowls only 2023+ there)
    S, E = [], []
    for y in YEARS:
        f = NC / "cfb_schedules" / f"cfb_schedules_{y}.csv.gz"
        if f.exists():
            S.append(pd.read_csv(f, low_memory=False))
        f = NC / "cfbfastR-data" / "schedules" / "csv" / f"cfb_schedules_{y}.csv"
        if f.exists():
            E.append(pd.read_csv(f, low_memory=False, usecols=["game_id", "home_pregame_elo", "away_pregame_elo"]))
    S = pd.concat(S, ignore_index=True)
    S = S[(S.home_division == "fbs") & (S.away_division == "fbs")].copy()
    S["game_id"] = S.game_id.astype("int64")
    S = S.drop_duplicates("game_id").merge(pd.concat(E).drop_duplicates("game_id"), on="game_id", how="left")
    # CFBD consensus closing spread (home perspective; negative = home favourite)
    M = []
    for y in YEARS:
        f = NC / "cfb_matchup_line" / f"cfb_matchup_line_{y}.csv"
        if f.exists():
            M.append(pd.read_csv(f, usecols=["game_id", "spread", "spread_open"]))
    M = pd.concat(M).drop_duplicates("game_id")
    S = S.merge(M, on="game_id", how="left")
    # per-book lines: closing spread + moneyline, mapped to home/away
    O = pd.read_csv(NC / "cfbfastR-data" / "betting" / "csv" / "cfb_line_odds.csv.gz")
    O = O[(O.season >= 2015) & O.market_type.isin(["spread", "money_line"]) & O.game_id.notna()].copy()
    O["game_id"] = O.game_id.astype("int64")
    T = pd.read_csv(NC / "cfbfastR-data" / "teams" / "teams_colors_logos.csv", encoding="latin-1")
    names = {}
    for _, r in T.iterrows():
        names[int(r.team_id)] = {str(v).lower() for v in (r.school, r.abbreviation, r.alt_name1, r.alt_name2, r.alt_name3)
                                 if isinstance(v, str)}

    def side(r):
        a = str(r.abbr).lower()
        hn, an = names.get(int(r.home_team_id), set()), names.get(int(r.away_team_id), set())
        if a in hn and a not in an:
            return "h"
        if a in an and a not in hn:
            return "a"
        try:
            away_d, home_d = str(r.game_desc).lower().split("@", 1)
        except ValueError:
            return None
        sh = max(difflib.SequenceMatcher(None, a, x).ratio() for x in hn | {home_d})
        sa = max(difflib.SequenceMatcher(None, a, x).ratio() for x in an | {away_d})
        return "h" if sh > sa + 0.15 else "a" if sa > sh + 0.15 else None

    O = O.dropna(subset=["home_team_id", "away_team_id"])
    O["side"] = O.apply(side, axis=1)
    O = O.dropna(subset=["side"])
    sp = O[O.market_type == "spread"].dropna(subset=["lines"]).copy()
    sp["home_line"] = np.where(sp.side == "h", sp.lines, -sp.lines)
    # a book's two rows must agree (home line = -away line); keep the median over books
    spm = sp.groupby("game_id").home_line.median().rename("spread_books")
    ml = O[O.market_type == "money_line"].dropna(subset=["odds"]).copy()
    ml = ml[ml.odds.abs() >= 100]
    ml["p"] = ml.odds.map(am_to_prob)
    pv = ml.pivot_table(index=["game_id", "book"], columns="side", values="p", aggfunc="first").dropna()
    pv["ph_nv"] = pv["h"] / (pv["h"] + pv["a"])
    pv = pv[(pv["h"] + pv["a"]).between(1.0, 1.15)]
    mlm = pv.groupby("game_id").ph_nv.median().rename("ph_mkt")
    S = S.merge(spm, on="game_id", how="left").merge(mlm, on="game_id", how="left")
    S["spread_c"] = S.spread.fillna(S.spread_books)
    # sanity: the two spread sources agree?
    both = S.dropna(subset=["spread", "spread_books"])
    agree = float((np.sign(both.spread) == np.sign(both.spread_books)).mean()) if len(both) else None
    print(f"spread sources: CFBD {S.spread.notna().sum()}, books {S.spread_books.notna().sum()}, "
          f"sign agreement {agree:.3f} on {len(both)}")
    S = S.dropna(subset=["home_points", "away_points", "spread_c"])
    S = S[S.spread_c != 0]
    # 1st-half points
    L = []
    for y in YEARS:
        for f in (NC / "espn_cfb_linescores" / f"linescores_{y}.csv.gz", NC / "espn_cfb_linescores" / f"linescores_{y}.csv"):
            if f.exists():
                L.append(pd.read_csv(f))
    L = pd.concat(L)
    L = L[L.period.isin([1, 2])].groupby(["game_id", "team_id"]).value.sum().reset_index()
    h1 = L.rename(columns={"team_id": "home_id", "value": "h1_home"})
    a1 = L.rename(columns={"team_id": "away_id", "value": "h1_away"})
    S = S.merge(h1, on=["game_id", "home_id"], how="left").merge(a1, on=["game_id", "away_id"], how="left")

    hf = S.spread_c < 0
    S["fav_home"] = hf
    S["fav_line"] = S.spread_c.abs()
    S["fav_win"] = np.where(hf, S.home_points > S.away_points, S.away_points > S.home_points).astype(int)
    S["fav_elo_diff"] = np.where(hf, S.home_pregame_elo - S.away_pregame_elo, S.away_pregame_elo - S.home_pregame_elo)
    S["fav_true_home"] = np.where(S.neutral_site.astype(str).str.lower() == "true", 0, np.where(hf, 1, -1))
    S["fav_mkt"] = np.where(hf, S.ph_mkt, 1 - S.ph_mkt)
    S["h1_ok"] = S.h1_home.notna() & S.h1_away.notna()
    S["fav_h1_lead"] = np.where(hf, S.h1_home > S.h1_away, S.h1_away > S.h1_home).astype(int)
    S["h1_tie"] = (S.h1_home == S.h1_away).astype(int)
    S["bowl"] = (S.season_type == "postseason").astype(int)
    S["split"] = np.where(S.season <= TRAIN_END, "TRAIN", "TEST")
    return S.reset_index(drop=True)


def bands(df, pcol, ycol):
    out = {}
    for i, lo in enumerate(BANDS):
        hi = BANDS[i + 1] if i + 1 < len(BANDS) else 1.01
        g = df[(df[pcol] >= lo) & (df[pcol] < hi)]
        gt = g[g.split == "TEST"]
        out[f"{lo:.2f}"] = {"n": int(len(g)), "win": round(float(g[ycol].mean()), 4) if len(g) else None,
                            "mean_model": round(float(g[pcol].mean()), 4) if len(g) else None,
                            "n_test": int(len(gt)), "win_test": round(float(gt[ycol].mean()), 4) if len(gt) else None}
    return out


def verdict(df, pcol, ycol, bnd):
    out = {}
    for tier, bar in ((1, 0.82), (2, 0.78)):
        for thr in BANDS:
            sub = [bnd[f"{b:.2f}"] for b in BANDS if b >= thr]
            t = df[(df[pcol] >= thr) & (df.split == "TEST")]
            tw = float(t[ycol].mean()) if len(t) else 0
            if all(s["n"] >= 200 and s["win"] is not None and s["win"] >= bar for s in sub) and len(t) >= 100 and tw >= bar:
                out[f"tier{tier}_from"] = {"threshold": thr, "test_n": int(len(t)), "test_win": round(tw, 4)}
                break
    if out:
        best = 1 if "tier1_from" in out else 2
        return {"tier": f"Tier {best}", "threshold": out[f"tier{best}_from"]["threshold"], **out}
    t = df[(df[pcol] >= 0.80) & (df.split == "TEST")]
    return {"tier": "FAIL", "threshold": None, "test_n_80plus": int(len(t)),
            "test_win_80plus": round(float(t[ycol].mean()), 4) if len(t) else None}


def main():
    S = load_games()
    tr = S[S.split == "TRAIN"]
    feats = {"spread": ["fav_line"], "elo": ["fav_elo_diff", "fav_true_home"], "comb": ["fav_line", "fav_elo_diff", "fav_true_home"]}
    W = {}
    for name, cols in feats.items():
        ok = tr.dropna(subset=cols)
        W[name] = logit_fit(ok[cols].to_numpy(float), ok.fav_win.to_numpy(float))
        S[f"p_{name}"] = np.nan
        m = S[cols].notna().all(axis=1)
        S.loc[m, f"p_{name}"] = logit_pred(W[name], S.loc[m, cols].to_numpy(float))
    # 1st half: P(fav leads at HT) from the spread (1X2 1st half: a tie loses), and DNB (tie void)
    h1 = tr[tr.h1_ok]
    W["h1_lead"] = logit_fit(h1[["fav_line"]].to_numpy(float), h1.fav_h1_lead.to_numpy(float))
    nt = h1[h1.h1_tie == 0]
    W["h1_dnb"] = logit_fit(nt[["fav_line"]].to_numpy(float), nt.fav_h1_lead.to_numpy(float))
    S["p_h1_lead"] = logit_pred(W["h1_lead"], S[["fav_line"]].to_numpy(float))
    S["p_h1_dnb"] = logit_pred(W["h1_dnb"], S[["fav_line"]].to_numpy(float))
    print(f"{len(S)} FBS v FBS games with a closing spread 2015-2026 ({S.bowl.sum()} bowls/playoff); "
          f"TRAIN {int((S.split == 'TRAIN').sum())}, TEST {int((S.split == 'TEST').sum())}")
    print("weights:", {k: [round(x, 5) for x in v] for k, v in W.items()})

    res = {"meta": {"games": int(len(S)), "bowls": int(S.bowl.sum()), "train": "2015-2022", "test": "2023-2026",
                    "weights": {k: [float(x) for x in v] for k, v in W.items()},
                    "pass_rule": "every band from threshold up >= 82% (T1) / 78% (T2) with n >= 200; TEST pooled n >= 100 at the bar",
                    "rules": "SportyBet American football: Winner (incl. overtime) = OT included; 1X2/1st half = regulation only"},
           "markets": {}}
    jobs = [("Winner incl OT | favourite", "fav_win", m, None) for m in ("spread", "elo", "comb")]
    jobs += [("1st half 1X2 | favourite", "fav_h1_lead", "h1_lead", "h1"),
             ("1st half DNB | favourite", "fav_h1_lead", "h1_dnb", "h1dnb")]
    for label, ycol, model, flt in jobs:
        pcol = f"p_{model}"
        for scope in ("all", "bowls"):
            d = S.dropna(subset=[pcol])
            if flt:
                d = d[d.h1_ok]
                if flt == "h1dnb":
                    d = d[d.h1_tie == 0]
            if scope == "bowls":
                d = d[d.bowl == 1]
            bnd = bands(d, pcol, ycol)
            v = verdict(d, pcol, ycol, bnd)
            key = f"{label} | {model} | {scope}"
            res["markets"][key] = {"bands": bnd, **v}
            print(f"\n{key}: {v}")
            for b, r in bnd.items():
                print(f"   {b}: n={r['n']:5} win={r['win']} model={r['mean_model']} | TEST n={r['n_test']} win={r['win_test']}")

    # Market comparison: model v no-vig moneyline (stand-in for SportyBet's probability)
    mk = {}
    d = S.dropna(subset=["fav_mkt", "p_spread"])
    d = d.assign(gap=d.p_spread - d.fav_mkt, gap_c=d.p_comb - d.fav_mkt)
    mk["n_with_moneyline"] = int(len(d))
    mk["mean_abs_gap_spread_model"] = round(float(d.gap.abs().mean()), 4)
    for col in ("gap", "gap_c"):
        hi = d[(d.p_spread >= 0.80) if col == "gap" else (d.p_comb >= 0.80)]
        q = hi[(hi[col] >= 0) & (hi[col] <= 0.15)]
        q120 = q[q.fav_mkt <= 0.80]   # SportyBet price >= 1.20 needs its no-margin chance below ~0.80
        mk[col] = {"model80_n": int(len(hi)), "model80_win": round(float(hi.fav_win.mean()), 4),
                   "gap_0_15_n": int(len(q)), "gap_0_15_win": round(float(q.fav_win.mean()), 4) if len(q) else None,
                   "gap_0_15_and_mkt_le_0.80_n": int(len(q120)),
                   "gap_0_15_and_mkt_le_0.80_win": round(float(q120.fav_win.mean()), 4) if len(q120) else None,
                   "gap_0_15_and_mkt_le_0.80_mean_mkt": round(float(q120.fav_mkt.mean()), 4) if len(q120) else None,
                   "gap_quantiles": {str(k): round(float(v), 4) for k, v in hi[col].quantile([.05, .25, .5, .75, .95]).items()}}
        # calibration of the market itself in the same band
    mb = {}
    for i, lo in enumerate(BANDS):
        hi_ = BANDS[i + 1] if i + 1 < len(BANDS) else 1.01
        g = d[(d.fav_mkt >= lo) & (d.fav_mkt < hi_)]
        mb[f"{lo:.2f}"] = {"n": int(len(g)), "win": round(float(g.fav_win.mean()), 4) if len(g) else None,
                           "n_test": int((g.split == "TEST").sum()),
                           "win_test": round(float(g[g.split == "TEST"].fav_win.mean()), 4) if (g.split == "TEST").any() else None}
    mk["market_prob_bands"] = mb
    res["market_check"] = mk
    print("\nmarket check:", json.dumps(mk, indent=1))
    (HERE / "reports" / "ncaaf_calib.json").write_text(json.dumps(res, indent=1))
    print("-> reports/ncaaf_calib.json")


if __name__ == "__main__":
    main()
