"""Darts backtest: SportyBet 180s markets (384 total, 385 home, 386 away, 381 most 180s), 372 1st set total legs,
314 total sets / total legs, 1264 "170 checkout in match: No". Pre-match model, previous matches only.

Data: tracking/darts/darts_fs.db (Flashscore, collect_darts_fs.py). Checks done before modelling (see results_darts.md):
  - A stat row that is missing means 0 (with that rule, set sums == match totals for 180s and legs in 100% of matches,
    and legs won == the leg-format score in 100%). The 2024 WC final (Humphries 23 v Littler 13 180s, 103.67/101.13)
    matches the press reports.
  - "Covered" = both 3-dart averages > 0. Players Championship has NO 180s/averages (legs only), MODUS has them for
    2020 only, UK Open for ~175 matches. So 180s are modelled on ~5.9k covered matches; the 67.8k matches (incl.
    Players Championship legs) feed only the leg Elo.
  - Format: set format = per-set rows exist. First-to target T = the winner's score (sets or legs). WC sets are
    first to 3 legs, the deciding WC set must be won by 2 (sudden death at 5-5); World Grand Prix sets first to 3,
    Masters (set era) first to 2. Leg-format draws (old Premier League 6-6) are left out.

Model (all fitted on TRAIN = earliest 65% of covered matches; TEST = latest 35%, never used to fit):
  1. Leg Elo over every match in time order (K per leg). P(win a leg) = logistic(a * Elo gap), a fitted on TRAIN.
  2. Total-legs / sets / 1st-set-legs distribution by exact DP from P(leg) and the format.
  3. Each player's 180s per leg played: decayed history of previous covered matches, shrunk (k pseudo-legs) to an
     Elo-based prior fitted on TRAIN. Poisson GLM on TRAIN: log mu = log(legs) + b . [1, log rate, Elo gap, MODUS,
     set format]; negative-binomial dispersion fitted on TRAIN. Total 180s = the two players convolved, mixed over legs.
  4. 170 checkout: per-leg rate by event class from TRAIN, Poisson over legs.
Lines: like SportyBet's ladder, the 7 x.5 lines around each match's own median (+-3). For each match, market, side
and band only the riskiest line inside the band is kept (one selection per match per band).

Pass rule: Tier 1 = every band from a threshold up wins >= 82% with n >= 200, and TEST pooled from the threshold
up (n >= 100) >= 82%. Tier 2 = the same with 78%.

  python darts_backtest.py            -> reports/darts_calib.json + reports/darts_backtest_out.txt
  python darts_backtest.py --live     also scores SportyBet's live darts markets (model vs SportyBet probability)
"""
from __future__ import annotations

import json
import math
import re
import sqlite3
import sys
import unicodedata
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import optimize, stats

HERE = Path(__file__).resolve().parent
DB = HERE.parent / "tracking" / "darts" / "darts_fs.db"
OUT_JSON = HERE / "reports" / "darts_calib.json"
OUT_TXT = HERE / "reports" / "darts_backtest_out.txt"
BANDS = [0.70, 0.75, 0.80, 0.85, 0.90]
K_ELO = 4.0          # Elo points per leg
DECAY = 0.97         # per previous match of that player
K_SHRINK = 40.0      # pseudo-legs of prior in the 180 rate
TRAIN_FRAC = 0.65
LINES_EACH_SIDE = 3

_lines: list[str] = []


def say(*a):
    s = " ".join(str(x) for x in a)
    print(s, flush=True)
    _lines.append(s)


# ---------------------------------------------------------------- data
def load() -> pd.DataFrame:
    con = sqlite3.connect(DB)
    M = pd.read_sql("SELECT * FROM darts_matches WHERE home_score IS NOT NULL", con)
    S = pd.read_sql("SELECT event_id, stage, side, stat, raw FROM darts_stats", con)
    S["raw"] = pd.to_numeric(S["raw"], errors="coerce")
    mt = S[S.stage == "match"].pivot_table(index="event_id", columns=["side", "stat"], values="raw")
    mt.columns = [f"{a}_{b}" for a, b in mt.columns]
    st = S[(S.stage != "match") & (S.stat == "legs")]
    nsets = st.groupby("event_id").stage.nunique().rename("nsets")
    s1 = st[st.stage == "set1"].pivot_table(index="event_id", columns="side", values="raw").fillna(0)
    s1h = s1.get("home", 0)
    s1a = s1.get("away", 0)
    s1h = s1h.rename("set1_h") if hasattr(s1h, "rename") else s1h
    s1a = s1a.rename("set1_a") if hasattr(s1a, "rename") else s1a
    s1 = (s1h + s1a).rename("set1_legs")
    D = M.set_index("event_id").join(mt).join(nsets).join(s1).join(s1h).join(s1a)
    D["setfmt"] = D.nsets.notna()
    D["tour"] = D.tournament.str.replace(r"players-championship-\d+$", "players-championship", regex=True)
    D["covered"] = (D.home_avg.fillna(0) > 0) & (D.away_avg.fillna(0) > 0)
    for s in ("home", "away"):
        for k in ("s180", "legs", "co_max", "co100"):
            c = f"{s}_{k}"
            if c not in D:
                D[c] = np.nan
            D.loc[D.covered, c] = D.loc[D.covered, c].fillna(0)
    # legs won: set format needs stats; leg format = the score
    D["hl"] = np.where(D.setfmt, D.home_legs, D.home_score)
    D["al"] = np.where(D.setfmt, D.away_legs, D.away_score)
    D["T"] = D[["home_score", "away_score"]].max(axis=1)
    D["draw"] = (D.home_score == D.away_score)
    D["modus"] = (D.tour == "world/modus-super-series").astype(float)
    D["dt"] = pd.to_datetime(D.timestamp, unit="s")
    return D.sort_values("timestamp")


# ---------------------------------------------------------------- legs / sets distributions
@lru_cache(maxsize=None)
def _first_to(T: int, p: float) -> tuple:
    """leg (or set) race first to T: returns ((total, P(A wins), P(B wins)) ...)"""
    q = 1 - p
    out = []
    for k in range(T):
        c = math.comb(T - 1 + k, k)
        out.append((T + k, c * p ** T * q ** k, c * q ** T * p ** k))
    return tuple(out)


@lru_cache(maxsize=None)
def _deciding_set(p: float, T: int) -> tuple:
    """WC deciding set: first to T but must lead by 2; sudden death at 5-5 (so max 6-5). -> ((legs, pA, pB) ...)"""
    q = 1 - p
    res = defaultdict(lambda: [0.0, 0.0])
    st = {(0, 0): 1.0}
    while st:
        nx = defaultdict(float)
        for (a, b), pr in st.items():
            for (a2, b2, w) in ((a + 1, b, p), (a, b + 1, q)):
                if (a2 >= T and a2 - b2 >= 2) or a2 == 6:
                    res[a2 + b2][0] += pr * w
                elif (b2 >= T and b2 - a2 >= 2) or b2 == 6:
                    res[a2 + b2][1] += pr * w
                else:
                    nx[(a2, b2)] += pr * w
        st = nx
    return tuple((n, v[0], v[1]) for n, v in sorted(res.items()))


@lru_cache(maxsize=None)
def match_dist(p: float, T: int, setfmt: bool, set_T: int = 3, win_by2: bool = False):
    """-> (legs pmf dict, sets pmf dict or None, set1-legs pmf dict or None)"""
    p = round(p, 3)
    if not setfmt:
        legs = defaultdict(float)
        for n, a, b in _first_to(T, p):
            legs[n] += a + b
        return dict(legs), None, None
    one = _first_to(set_T, p)
    s_a = sum(a for _, a, _ in one)
    set1 = {n: a + b for n, a, b in one}
    # state: (sets A, sets B) -> legs pmf
    st = {(0, 0): {0: 1.0}}
    legs, sets = defaultdict(float), defaultdict(float)
    while st:
        nx = defaultdict(lambda: defaultdict(float))
        for (a, b), pm in st.items():
            dec = win_by2 and a == T - 1 and b == T - 1
            rows = _deciding_set(p, set_T) if dec else one
            for n, pa, pb in rows:
                for (a2, b2, w) in ((a + 1, b, pa), (a, b + 1, pb)):
                    if w <= 0:
                        continue
                    for l0, v in pm.items():
                        if a2 == T or b2 == T:
                            legs[l0 + n] += v * w
                            sets[a2 + b2] += v * w
                        else:
                            nx[(a2, b2)][l0 + n] += v * w
        st = {k: dict(v) for k, v in nx.items()}
    return dict(legs), dict(sets), set1


def fmt_of(row) -> tuple:
    t = row.tour
    if not row.setfmt:
        return (int(row["T"]), False, 3, False)
    if "masters" in t:
        return (int(row["T"]), True, 2, False)
    return (int(row["T"]), True, 3, "world-championship" in t)


# ---------------------------------------------------------------- pass 1: Elo + raw rolling history
def pass1(D: pd.DataFrame) -> pd.DataFrame:
    elo = defaultdict(lambda: 1500.0)
    w180, wlegs = defaultdict(float), defaultdict(float)
    nmatch = defaultdict(int)
    rec = []
    for eid, r in zip(D.index, D.itertuples()):
        h, a = r.home, r.away  # Flashscore ids are per match; the player key is the name ('Littler L.')
        rec.append((eid, elo[h], elo[a], w180[h], wlegs[h], w180[a], wlegs[a], nmatch[h], nmatch[a]))
        hl, al = r.hl, r.al
        if pd.notna(hl) and pd.notna(al) and hl + al > 0:
            e = 1 / (1 + 10 ** (-(elo[h] - elo[a]) / 400))
            d = K_ELO * (hl - e * (hl + al))
            elo[h] += d
            elo[a] -= d
            nmatch[h] += 1
            nmatch[a] += 1
        if r.covered:
            L = r.home_legs + r.away_legs
            for pid, s in ((h, r.home_s180), (a, r.away_s180)):
                w180[pid] = w180[pid] * DECAY + s
                wlegs[pid] = wlegs[pid] * DECAY + L
    R = pd.DataFrame(rec, columns=["event_id", "elo_h", "elo_a", "w180_h", "wl_h", "w180_a", "wl_a", "nm_h", "nm_a"])
    state = {"elo": dict(elo), "w180": dict(w180), "wlegs": dict(wlegs)}
    return D.join(R.set_index("event_id")), state


# ---------------------------------------------------------------- fitting
def fit_leg_scale(X: pd.DataFrame) -> float:
    d = (X.elo_h - X.elo_a).values / 400
    hl, al = X.hl.values, X.al.values

    def nll(a):
        p = 1 / (1 + 10 ** (-a * d))
        p = np.clip(p, 1e-6, 1 - 1e-6)
        return -(hl * np.log(p) + al * np.log(1 - p)).sum()
    return float(optimize.minimize_scalar(nll, bounds=(0.2, 3), method="bounded").x)


def long_players(X: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for side, o in (("h", "a"), ("a", "h")):
        sd = "home" if side == "h" else "away"
        rows.append(pd.DataFrame({
            "event_id": X.index, "side": side, "y": X[f"{sd}_s180"].values, "L": (X.home_legs + X.away_legs).values,
            "w180": X[f"w180_{side}"].values, "wl": X[f"wl_{side}"].values, "elo": X[f"elo_{side}"].values,
            "elo_o": X[f"elo_{o}"].values, "modus": X.modus.values, "setfmt": X.setfmt.astype(float).values}))
    return pd.concat(rows, ignore_index=True)


def fit_prior(P: pd.DataFrame):
    """180s per leg as a function of Elo, among player-matches with >= 30 decayed legs of history (TRAIN)."""
    Q = P[P.wl >= 30]
    x = (Q.elo - 1500) / 100
    yr = Q.w180 / Q.wl
    A = np.vstack([np.ones(len(Q)), x, Q.modus]).T
    coef, *_ = np.linalg.lstsq(A * np.sqrt(Q.wl.values)[:, None], yr.values * np.sqrt(Q.wl.values), rcond=None)
    return coef


def prior_rate(coef, elo, modus):
    return np.clip(coef[0] + coef[1] * (np.asarray(elo) - 1500) / 100 + coef[2] * np.asarray(modus), 0.02, 0.8)


def design(P, coef):
    pr = prior_rate(coef, P.elo, P.modus)
    rate = (P.w180 + K_SHRINK * pr) / (P.wl + K_SHRINK)
    return np.vstack([np.ones(len(P)), np.log(rate), (P.elo - P.elo_o) / 400, P.modus, P.setfmt]).T


def fit_glm(Xd, y, off):
    def nll(b):
        eta = Xd @ b + off
        return -(y * eta - np.exp(eta)).sum()

    def grad(b):
        mu = np.exp(Xd @ b + off)
        return -Xd.T @ (y - mu)
    b0 = np.zeros(Xd.shape[1])
    b0[0] = math.log(max(y.sum() / np.exp(off).sum(), 1e-3))
    b0[1] = 1.0
    return optimize.minimize(nll, b0, jac=grad, method="BFGS").x


def fit_alpha(y, mu):
    def nll(al):
        n = 1 / al
        return -stats.nbinom.logpmf(y, n, n / (n + mu)).sum()
    return float(optimize.minimize_scalar(nll, bounds=(1e-4, 2), method="bounded").x)


# ---------------------------------------------------------------- predictive distributions
NMAX = 60


def nb_pmf(mu, alpha):
    k = np.arange(NMAX)
    n = 1 / alpha
    return stats.nbinom.pmf(k, n, n / (n + mu))


def predict_match(legs_pmf, rate_h, rate_a, alpha):
    """rate_x = expected 180s per leg played. -> pmfs (home, away, total) and P(home most), P(away most), P(draw)"""
    ph, pa, pt = np.zeros(NMAX), np.zeros(NMAX), np.zeros(2 * NMAX - 1)
    most = np.zeros(3)
    for L, w in legs_pmf.items():
        if w < 1e-7:
            continue
        a, b = nb_pmf(rate_h * L, alpha), nb_pmf(rate_a * L, alpha)
        ph += w * a
        pa += w * b
        pt += w * np.convolve(a, b)
        ca = np.cumsum(a)
        cb = np.cumsum(b)
        p_hmore = (a[1:] * cb[:-1]).sum()
        p_amore = (b[1:] * ca[:-1]).sum()
        most += w * np.array([p_hmore, p_amore, 1 - p_hmore - p_amore])
    return ph, pa, pt[:NMAX], most


def ladder(pmf, n_side=LINES_EACH_SIDE):
    """x.5 lines around the median: returns [(line, P(over))]"""
    cdf = np.cumsum(pmf)
    tot = cdf[-1]
    over = [(k + 0.5, max(0.0, tot - cdf[k]) / tot) for k in range(len(pmf) - 1)]
    mid = min(range(len(over)), key=lambda i: abs(over[i][1] - 0.5))
    return over[max(0, mid - n_side): mid + n_side + 1]


def band_of(p):
    b = None
    for x in BANDS:
        if p >= x:
            b = x
    return b


# ---------------------------------------------------------------- main backtest
def run(live: bool = False):
    D = load()
    say(f"matches {len(D)}, covered (180s/averages) {int(D.covered.sum())}")
    D, state = pass1(D)
    E = D[D.covered & ~D.draw & (D.nm_h >= 0)].copy()
    E = E[(E.home_legs + E.away_legs) > 0]
    cut = E.timestamp.quantile(TRAIN_FRAC)
    E["test"] = E.timestamp > cut
    say(f"evaluated {len(E)}; TRAIN to {pd.to_datetime(cut, unit='s').date()}, TEST {int(E.test.sum())} matches")
    TR = E[~E.test]
    a_leg = fit_leg_scale(D[(D.timestamp <= cut) & D.hl.notna() & (D.nm_h >= 10) & (D.nm_a >= 10)])
    say(f"leg-win scale a = {a_leg:.3f}")
    PT = long_players(TR)
    coef = fit_prior(PT)
    say(f"prior 180/leg = {coef[0]:.3f} + {coef[1]:.3f}*(Elo-1500)/100 + {coef[2]:.3f}*MODUS")
    off = np.log(PT.L.values)
    b = fit_glm(design(PT, coef), PT.y.values, off)
    mu = np.exp(design(PT, coef) @ b + off)
    alpha = fit_alpha(PT.y.values, mu)
    say(f"GLM b = {np.round(b, 3).tolist()} [const, log rate, Elo gap, MODUS, set fmt]; NB alpha = {alpha:.4f}")
    co_rate = {}
    for m in (0.0, 1.0):
        Z = TR[TR.modus == m]
        co_rate[m] = float(((Z.home_co_max == 170).astype(int) + (Z.away_co_max == 170).astype(int)).sum()
                           / (Z.home_legs + Z.away_legs).sum())
    say(f"170 checkouts per leg (TRAIN): PDC TV {co_rate[0.0]:.4f}, MODUS {co_rate[1.0]:.4f}")

    PE = long_players(E)
    lam = np.exp(design(PE, coef) @ b)  # per-leg 180 rate
    nE = len(E)
    rate_h, rate_a = lam[:nE], lam[nE:]

    sel = []  # (event, tour, test, market, side, band, p, won, line)
    calib_rows = []
    for i, (eid, r) in enumerate(E.iterrows()):
        T, setfmt, set_T, wb2 = fmt_of(r)
        p = 1 / (1 + 10 ** (-a_leg * (r.elo_h - r.elo_a) / 400))
        legs_pmf, sets_pmf, set1_pmf = match_dist(round(p, 3), T, setfmt, set_T, wb2)
        ph, pa, pt, most = predict_match(legs_pmf, rate_h[i], rate_a[i], alpha)
        y_h, y_a = r.home_s180, r.away_s180
        calib_rows.append({"tour": r.tour, "edition": r.edition, "test": bool(r.test),
                           "exp": float((np.arange(NMAX) * pt).sum() / pt.sum()), "act": float(y_h + y_a),
                           "exp_legs": float(sum(k * v for k, v in legs_pmf.items())),
                           "act_legs": float(r.home_legs + r.away_legs)})
        base = dict(e=eid, tour=r.tour, test=bool(r.test), fmt=("sets" if setfmt else "legs") + f"FT{T}")
        cand = []
        for mk, pmf, y in (("384 total 180s", pt, y_h + y_a), ("385 home 180s", ph, y_h), ("386 away 180s", pa, y_a)):
            for line, po in ladder(pmf):
                cand.append((mk, "Over", line, po, y > line))
                cand.append((mk, "Under", line, 1 - po, y < line))
        fav = 0 if most[0] >= most[1] else 1
        cand.append(("381 most 180s", "favourite", 0, most[fav], (y_h > y_a) if fav == 0 else (y_a > y_h)))
        # 186 match winner and 202 1st set winner, favourite side (added 22 Dec 2026)
        if setfmt:
            s_a = sum(a for _, a, _ in _first_to(set_T, round(p, 3)))
            pw = sum(a for _, a, _ in _first_to(T, s_a))  # deciding-set win-by-2 ignored (small)
            if pd.notna(r.get("set1_h")) and pd.notna(r.get("set1_a")) and r.set1_h != r.set1_a:
                ps1 = max(s_a, 1 - s_a)
                cand.append(("202 1st set winner", "favourite", 0, ps1, (r.set1_h > r.set1_a) == (s_a >= 0.5)))
        else:
            pw = sum(a for _, a, _ in _first_to(T, round(p, 3)))
        cand.append(("186 winner", "favourite", 0, max(pw, 1 - pw), (r.home_score > r.away_score) == (pw >= 0.5)))
        Lpmf = np.zeros(80)
        for k, v in legs_pmf.items():
            Lpmf[k] += v
        nl = r.home_legs + r.away_legs
        if setfmt:
            spmf = np.zeros(30)
            for k, v in sets_pmf.items():
                spmf[k] += v
            ns = r.home_score + r.away_score
            for line, po in ladder(spmf, 2):
                cand.append(("314 total sets", "Over", line, po, ns > line))
                cand.append(("314 total sets", "Under", line, 1 - po, ns < line))
            if pd.notna(r.set1_legs):
                s1 = np.zeros(8)
                for k, v in set1_pmf.items():
                    s1[k] += v
                for line in (2.5, 3.5, 4.5) if set_T == 3 else (1.5, 2.5):
                    po = s1[int(line + 0.5):].sum()
                    cand.append(("372 1st set total legs", "Over", line, po, r.set1_legs > line))
                    cand.append(("372 1st set total legs", "Under", line, 1 - po, r.set1_legs < line))
        else:
            for line, po in ladder(Lpmf, 2):
                cand.append(("total legs", "Over", line, po, nl > line))
                cand.append(("total legs", "Under", line, 1 - po, nl < line))
        rc = co_rate[r.modus]
        p_no170 = sum(v * math.exp(-rc * k) for k, v in legs_pmf.items())
        cand.append(("1264 170 checkout", "No", 0, p_no170, not (r.home_co_max == 170 or r.away_co_max == 170)))
        # keep the riskiest line per (market, side, band)
        best = {}
        for mk, sd, line, pr, won in cand:
            bd = band_of(pr)
            if bd is None or pr >= 0.999:
                continue
            k = (mk, sd, bd)
            if k not in best or pr < best[k][1]:
                best[k] = (line, pr, bool(won))
        for (mk, sd, bd), (line, pr, won) in best.items():
            sel.append({**base, "market": mk, "side": sd, "band": bd, "p": pr, "won": won, "line": line})
        if i % 1000 == 0:
            print(f"  {i}/{nE}", flush=True)
    S = pd.DataFrame(sel)
    C = pd.DataFrame(calib_rows)
    say("\n== bias check: expected vs actual per match (total 180s, total legs)")
    bias = {}
    for k, g in list(C.groupby("tour")) + [("ALL TEST", C[C.test])] + [
            (f"WC {e}", g) for e, g in C[C.tour == "world/pdc-world-championship"].groupby("edition")]:
        bias[k] = {"n": len(g), "exp180": g.exp.mean(), "act180": g.act.mean(), "exp_legs": g.exp_legs.mean(),
                   "act_legs": g.act_legs.mean()}
        say(f"  {k:42s} n={len(g):5d}  180s exp {g.exp.mean():5.2f} act {g.act.mean():5.2f}   "
            f"legs exp {g.exp_legs.mean():5.2f} act {g.act_legs.mean():5.2f}")
    # player markets pooled (385 + 386 = a player's own 180s)
    pool = S[S.market.isin(["385 home 180s", "386 away 180s"])].copy()
    pool["market"] = "385+386 player 180s"
    S = pd.concat([S, pool], ignore_index=True)
    result = report(S)
    result["bias"] = bias
    out = {"meta": {"matches_evaluated": nE, "train_to": str(pd.to_datetime(cut, unit="s").date()),
                    "test_matches": int(E.test.sum()), "a_leg": a_leg, "prior": coef.tolist(), "glm": b.tolist(),
                    "alpha": alpha, "co170_rate": co_rate, "bands": BANDS,
                    "rule": "Tier1: every band from threshold up >=82% n>=200, TEST pooled n>=100 >=82%; Tier2 78%"},
           **result}
    if live:
        out["live"] = live_check(state, a_leg, coef, b, alpha, co_rate, result)
    OUT_JSON.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
    OUT_TXT.write_text("\n".join(_lines), encoding="utf-8")
    say(f"wrote {OUT_JSON} and {OUT_TXT}")


def verdict(g: pd.DataFrame, bar: float):
    for t in BANDS:
        rows = [g[g.band == x] for x in BANDS if x >= t]
        if any(len(x) < 200 or x.won.mean() < bar for x in rows):
            continue
        te = g[(g.band >= t) & g.test]
        if len(te) >= 100 and te.won.mean() >= bar:
            return t, float(te.won.mean()), len(te)
    return None


def report(S: pd.DataFrame) -> dict:
    res = {"markets": {}, "by_competition": {}}
    for (mk, sd), g in S.groupby(["market", "side"]):
        bands = {}
        say(f"\n== {mk} {sd}")
        say(f"  band   n_all  win_all  model   n_test win_test")
        for bd in BANDS:
            x = g[g.band == bd]
            if not len(x):
                continue
            xt = x[x.test]
            bands[str(bd)] = {"n": len(x), "win": float(x.won.mean()), "model": float(x.p.mean()),
                              "n_test": len(xt), "win_test": float(xt.won.mean()) if len(xt) else None}
            say(f"  {bd:.2f}  {len(x):6d}  {x.won.mean():.3f}   {x.p.mean():.3f}  {len(xt):6d}  "
                f"{(xt.won.mean() if len(xt) else float('nan')):.3f}")
        v1, v2 = verdict(g, 0.82), verdict(g, 0.78)
        tier = ("Tier 1" if v1 else "Tier 2" if v2 else "FAIL")
        v = v1 or v2
        info = {"tier": tier, "threshold": v[0] if v else None, "test_win": v[1] if v else None,
                "test_n": v[2] if v else None, "bands": bands}
        say(f"  -> {tier}" + (f" from model {v[0]:.2f} (TEST {v[1]:.3f}, n={v[2]})" if v else ""))
        # competitions at 0.80+
        comp = {}
        for (tr, fm), c in g[g.band >= 0.80].groupby(["tour", "fmt"]):
            if len(c) >= 30:
                comp[f"{tr} {fm}"] = {"n": len(c), "win": float(c.won.mean()), "n_test": int(c.test.sum()),
                                      "win_test": float(c[c.test].won.mean()) if c.test.any() else None}
        info["by_competition_80plus"] = comp
        weak = {k: v for k, v in comp.items() if v["win"] < 0.82 and v["n"] >= 50}
        if weak:
            say("  weak competitions at model 0.80+: " + "; ".join(f"{k} {v['win']:.3f} (n={v['n']})" for k, v in weak.items()))
        wc = {k: v for k, v in comp.items() if "world-championship" in k}
        for k, v in wc.items():
            say(f"  WC {k}: 0.80+ {v['win']:.3f} n={v['n']} (TEST {v['win_test'] if v['win_test'] is None else round(v['win_test'], 3)}, n={v['n_test']})")
        # World Championship alone (the event SportyBet lists in December), split by format, per band
        wcb = {}
        for fm, c in g[g.tour == "world/pdc-world-championship"].groupby("fmt"):
            rows = {}
            for bd in BANDS:
                x = c[c.band == bd]
                if len(x):
                    rows[str(bd)] = {"n": len(x), "win": float(x.won.mean()), "n_test": int(x.test.sum()),
                                     "win_test": float(x[x.test].won.mean()) if x.test.any() else None}
            wcb[fm] = rows
            if len(c[c.band >= 0.80]) >= 30:
                say(f"  WC {fm} per band: " + ", ".join(f"{k}: {v['win']:.3f} n={v['n']}" for k, v in rows.items()))
        info["wc_bands"] = wcb
        res["markets"][f"{mk} | {sd}"] = info
    return res


# ---------------------------------------------------------------- live check
def _key(name: str) -> str:
    """'Littler, Luke' / 'Littler L.' -> 'littler l'"""
    name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    if "," in name:
        sur, first = [x.strip() for x in name.split(",", 1)]
    else:
        parts = name.replace(".", "").split()
        sur, first = " ".join(parts[:-1]), parts[-1] if len(parts) > 1 else ""
    sur = re.sub(r"[^a-z ]", "", sur.lower()).strip()
    return f"{sur} {first[:1].lower()}"


def live_check(state, a_leg, coef, b, alpha, co_rate, result):
    from book_favs import http, sporty_all
    con = sqlite3.connect(DB)
    ids = {}
    amb = defaultdict(set)
    for (name,) in con.execute("SELECT home FROM darts_matches UNION SELECT away FROM darts_matches"):
        ids[_key(name)] = name
        amb[_key(name)].add(name)
    elo, w180, wl = state["elo"], state["w180"], state["wlegs"]
    evs = sporty_all(22)
    rows, out = [], []
    # two different SportyBet players with the same 'surname + initial' (e.g. Ross and Raymond Smith) cannot be
    # told apart in Flashscore's short names: skip them
    full = defaultdict(set)
    for e in evs:
        for n in (e.get("homeTeamName", ""), e.get("awayTeamName", "")):
            full[_key(n)].add(n)
    clash = {k for k, v in full.items() if len(v) > 1}
    if clash:
        say(f"  ambiguous short names skipped: {sorted(clash)}")
    say("\n== LIVE SportyBet darts (model vs SportyBet no-margin probability)")
    for e in evs:
        d = http(f"https://www.sportybet.com/api/ng/factsCenter/event?eventId={e['eventId']}&productId=3").get("data") or {}
        hn, an = d.get("homeTeamName", ""), d.get("awayTeamName", "")
        h, a = ids.get(_key(hn)), ids.get(_key(an))
        if _key(hn) in clash:
            h = None
        if _key(an) in clash:
            a = None
        T = None
        for m in d.get("markets") or []:
            mm = re.search(r"bestof:(\d+)", m.get("specifier") or "")
            if str(m.get("id")) == "532" and mm:
                T = (int(mm.group(1)) + 1) // 2
        tour = e.get("_tour", "")
        if not (h and a and T):
            say(f"  skip {hn} v {an}: player id {bool(h)}/{bool(a)}, format {T}")
            continue
        setfmt = True  # every live event today is the World Championship (sets)
        p = 1 / (1 + 10 ** (-a_leg * (elo.get(h, 1500) - elo.get(a, 1500)) / 400))
        legs_pmf, sets_pmf, set1_pmf = match_dist(round(p, 3), T, setfmt, 3, "World Championship" in tour)
        lam = []
        for me, op in ((h, a), (a, h)):
            P = pd.DataFrame({"w180": [w180.get(me, 0)], "wl": [wl.get(me, 0)], "elo": [elo.get(me, 1500)],
                              "elo_o": [elo.get(op, 1500)], "modus": [0.0], "setfmt": [1.0]})
            lam.append(float(np.exp(design(P, coef) @ b)[0]))
        ph, pa, pt, most = predict_match(legs_pmf, lam[0], lam[1], alpha)
        for m in d.get("markets") or []:
            mid, spec = str(m.get("id")), m.get("specifier") or ""
            mt = re.search(r"total=([\d.]+)", spec)
            for o in m.get("outcomes") or []:
                if not (o.get("odds") and o.get("probability")):
                    continue
                price, sp = float(o["odds"]), float(o["probability"])
                desc = o.get("desc", "")
                mp, key = None, None
                if mid in ("384", "385", "386") and mt:
                    line = float(mt.group(1))
                    pmf = {"384": pt, "385": ph, "386": pa}[mid]
                    po = pmf[int(line + 0.5):].sum() / pmf.sum()
                    mp = po if desc.startswith("Over") else 1 - po
                    key = {"384": "384 total 180s", "385": "385+386 player 180s", "386": "385+386 player 180s"}[mid]
                    key += " | " + ("Over" if desc.startswith("Over") else "Under")
                elif mid == "372" and mt and set1_pmf:
                    line = float(mt.group(1))
                    po = sum(v for k, v in set1_pmf.items() if k > line)
                    mp = po if desc.startswith("Over") else 1 - po
                    key = "372 1st set total legs | " + ("Over" if desc.startswith("Over") else "Under")
                elif mid == "314" and mt:
                    line = float(mt.group(1))
                    po = sum(v for k, v in sets_pmf.items() if k > line)
                    mp = po if desc.startswith("Over") else 1 - po
                    key = "314 total sets | " + ("Over" if desc.startswith("Over") else "Under")
                elif mid == "381":
                    mp = most[0] if desc == hn else most[1] if desc == an else most[2]
                    key = "381 most 180s | favourite"
                elif mid == "1264" and desc == "No":
                    mp = sum(v * math.exp(-co_rate[0.0] * k) for k, v in legs_pmf.items())
                    key = "1264 170 checkout | No"
                if mp is None:
                    continue
                info = result["markets"].get(key, {})
                thr = info.get("threshold")
                rows.append({"event": f"{hn} v {an}", "start": d.get("estimateStartTime"), "market": mid,
                             "spec": spec, "sel": desc, "price": price, "sporty_p": sp, "model_p": float(mp),
                             "edge": float(mp) - sp, "tier": info.get("tier", "untested"), "threshold": thr,
                             "qualifies": bool(thr is not None and mp >= thr and 0 <= mp - sp <= 0.15 and price >= 1.20)})
    R = pd.DataFrame(rows)
    if R.empty:
        return {"selections": 0}
    say(f"  {R.event.nunique()} events, {len(R)} selections scored")
    say(f"  mean |model - SportyBet| by market: " + ", ".join(
        f"{k} {v:.3f}" for k, v in R.assign(ad=(R.edge).abs()).groupby("market").ad.mean().items()))
    ov = R[R.sel.str.startswith("Over")]
    say(f"  mean (model - SportyBet) on the OVER side (negative = we expect fewer): " + ", ".join(
        f"{k} {v:+.3f}" for k, v in ov.groupby("market").edge.mean().items()))
    q = R[R.qualifies]
    say(f"  selections in a passed band with model 0-15 pts above SportyBet and price >= 1.20: {len(q)}")
    for x in q.sort_values("model_p", ascending=False).head(40).itertuples():
        say(f"    {x.event} | {x.market} {x.spec} {x.sel} @ {x.price} model {x.model_p:.3f} Sporty {x.sporty_p:.3f} ({x.tier})")
    s = R[(R.model_p >= 0.80)]
    say(f"  selections with model >= 0.80: {len(s)}; of those price >= 1.20: {int((s.price >= 1.2).sum())}; "
        f"model >= SportyBet: {int((s.edge >= 0).sum())}")
    return {"selections": len(R), "qualifying": q.to_dict("records"), "all": R.to_dict("records")}


if __name__ == "__main__":
    run(live="--live" in sys.argv)
