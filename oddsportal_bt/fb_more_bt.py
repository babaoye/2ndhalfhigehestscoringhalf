"""Football: every SportyBet goal market still untested on 22 Dec 2026 (census of short-priced markets).

Same market-implied model as gaps_backtest.py: home/away goal rates solved from the fair 1X2 + Over 2.5 price,
split into halves with the 1st-half share fitted on TRAIN. Markets (SportyBet ids, outcomes read live on 22 Dec):
  450001/2/3 + 810001  Goal Bounds (match / home / away / 1st half): goals in a range, e.g. "1-4", "0-2", "1-3+"
  450004/5/6 + 810002  Excluded Number of Goals: goals != k ("5+" / "3+" = fewer than that)
  548/549/550/552/553  Multigoals (match, home, away, 1st half, 2nd half), incl. "No goal"
  56/57                Team to score in both halves YES (No side was tested before)
  854-859              Home/Draw/Away or Over/Under 2.5 (Yes and No)
  900041               No draw & both teams score (Yes / No)
  1179                 1st-half result or match result (Home / Draw / Away)
  13                   Away No Bet (away win = void; rate over non-void games)
  60010/11/12/20/21    team scores 2 / 3+ goals in a row (needs goal order: FootyStats goal minutes only)
  60302-60307          team leads by 1/2/3 goals at any time (goal order: FootyStats only)
Not tested: 60180 "Early Goals" (settlement rule unclear: prices do not fit "goals in the first N minutes"),
  900987 Penalty Awarded (no penalty data in these files), 60200 1X2-1UP (early-payout rule, not a plain result).

Data: football-data.co.uk (avg prices) + FootyStats CSVs. TEST = from 2025-07-01. Bands of 0.025.
Pass: Tier 1 = every band from the threshold up >= 82% with n >= 200 and TEST pooled >= 82%; Tier 2 at 78%.

  python fb_more_bt.py   -> reports/fb_more_calib.json + reports/fb_more_bt_out.txt
"""
import collections, json, math, sys
from pathlib import Path

import numpy as np

from gaps_backtest import FT_TEST, load_fd, load_fs, fs_goal_matches, pmf, solve_lams

HERE = Path(__file__).parent
RES = collections.defaultdict(lambda: [0, 0, 0, 0])  # (market, band) -> won, n, test_won, test_n
LG = collections.defaultdict(lambda: [0, 0])          # (market, league) at p >= .80


def band(p):
    return f"{math.floor(p * 40) / 40:.3f}"


def rec(name, p, won, test, lg):
    if won is None or p < 0.70:
        return
    r = RES[(name, band(p))]
    r[0] += won; r[1] += 1
    if test:
        r[2] += won; r[3] += 1
    if p >= .80:
        LG[(name, lg)][0] += won; LG[(name, lg)][1] += 1


# ---------- score-based events over (a,b,c,d) = 1H home, 1H away, 2H home, 2H away
_K = 8
A_, B_, C_, D_ = [x.ravel() for x in np.meshgrid(*[np.arange(_K)] * 4, indexing="ij")]


def events(a, b, c, d):
    """dict name -> bool (or None = void). Works on numpy arrays or ints."""
    H, A = a + c, b + d
    T, T1, T2 = H + A, a + b, c + d
    o = {}
    for nm, x, top in (("match", T, 5), ("home", H, 3), ("away", A, 3), ("1H", T1, 3)):
        for lo in range(0, top + 1):
            for hi in range(lo, top + 1):
                lab = f"{lo}-{hi}" + ("+" if hi == top else "") if hi > lo else (f"{lo}+" if lo == top else f"{lo}")
                o[f"goal bounds {nm} {lab}"] = (x >= lo) & ((x <= hi) | (hi == top))
        for k in range(0, top + 1):
            o[f"excluded {nm} {k}{'+' if k == top else ''}"] = (x != k) if k < top else (x < top)
    for nm, x in (("home", H), ("away", A), ("1H", T1), ("2H", T2)):
        for lo, hi in ((1, 2), (1, 3), (2, 3)):
            o[f"multigoals {nm} {lo}-{hi}"] = (x >= lo) & (x <= hi)
        o[f"multigoals {nm} No goal"] = x == 0
    o["home score both halves Yes"] = (a >= 1) & (c >= 1)
    o["away score both halves Yes"] = (b >= 1) & (d >= 1)
    for L in (1.5, 2.5, 3.5):
        for side, w in (("Home", H > A), ("Draw", H == A), ("Away", A > H)):
            for ou, t in (("Over", T > L), ("Under", T < L)):
                o[f"{side} or {ou} {L} Yes"] = w | t
                o[f"{side} or {ou} {L} No"] = ~(w | t) if not isinstance(w, bool) else not (w or t)
    nd_gg = (H != A) & (H >= 1) & (A >= 1)
    o["no draw & GG Yes"] = nd_gg
    o["no draw & GG No"] = ~nd_gg if not isinstance(nd_gg, (bool, np.bool_)) else not nd_gg
    o["1H or FT result Home"] = (a > b) | (H > A)
    o["1H or FT result Draw"] = (a == b) | (H == A)
    o["1H or FT result Away"] = (b > a) | (A > H)
    return o


_EV = events(A_, B_, C_, D_)
EV_NAMES = list(_EV)
EV_MAT = np.stack([np.asarray(_EV[k], bool) for k in EV_NAMES], 1).astype(np.float32)


# ---------- goal-order events: exact DP over goal sequences (each goal is home with prob q = lh/(lh+la))
NMAX = 14


def seq_probs(lh, la):
    """(N, E2) probabilities of order events, given home/away rates (Poisson process => iid goal order)."""
    lt = lh + la
    q = lh / np.maximum(lt, 1e-9)
    N = len(q)
    pn = np.stack([np.exp(-lt + n * np.log(np.maximum(lt, 1e-9)) - math.lgamma(n + 1)) for n in range(NMAX + 1)], 1)
    pn[:, -1] = 1 - pn[:, :-1].sum(1)
    out = {}
    # runs: state (last team 0/1, run length 1..R) or absorbed; separate trackers for home-run, away-run, any-run
    for R in (2, 3):
        for who in ("home", "away", "any"):
            # state vec: [none-yet, h1..h(R-1), a1..a(R-1), done]
            S = 2 * (R - 1) + 2
            st = np.zeros((N, S)); st[:, 0] = 1
            hit = np.zeros(N)
            for n in range(1, NMAX + 1):
                new = np.zeros_like(st)
                done = st[:, -1].copy()
                # home goal from state
                for s in range(S - 1):
                    p = st[:, s]
                    if s == 0: hl, al = 0, 0
                    elif s <= R - 1: hl, al = s, 0
                    else: hl, al = 0, s - (R - 1)
                    # home scores
                    nh = hl + 1
                    if nh >= R and who in ("home", "any"): new[:, -1] += p * q
                    else: new[:, min(nh, R - 1)] += p * q
                    na = al + 1
                    if na >= R and who in ("away", "any"): new[:, -1] += p * (1 - q)
                    else: new[:, (R - 1) + min(na, R - 1)] += p * (1 - q)
                new[:, -1] += done
                st = new
                hit += pn[:, n] * st[:, -1] if n < NMAX else (1 - pn[:, :n].sum(1)) * st[:, -1]
            nm = {"home": "home", "away": "away", "any": "any team"}[who]
            out[f"{nm} {R}+ goals in a row No"] = 1 - hit
    for L in (1, 2, 3):
        for who in ("home", "away", "any"):
            W = 2 * NMAX + 1  # lead -NMAX..NMAX, index lead + NMAX
            st = np.zeros((N, W)); st[:, NMAX] = 1
            done = np.zeros(N); hit = np.zeros(N)
            for n in range(1, NMAX + 1):
                new = np.zeros_like(st)
                new[:, 1:] += st[:, :-1] * q[:, None]
                new[:, :-1] += st[:, 1:] * (1 - q)[:, None]
                if who in ("home", "any"):
                    done += new[:, NMAX + L:].sum(1); new[:, NMAX + L:] = 0
                if who in ("away", "any"):
                    done += new[:, :NMAX - L + 1].sum(1); new[:, :NMAX - L + 1] = 0
                st = new
                w = pn[:, n] if n < NMAX else 1 - pn[:, :n].sum(1)
                hit += w * done
            nm = {"home": "home", "away": "away", "any": "any team"}[who]
            out[f"{nm} lead by {L} at any time No"] = 1 - hit
    names = list(out)
    return names, np.stack([out[k] for k in names], 1)


def seq_actual(mh, ma):
    """goal order from FootyStats minutes; None if two goals share a minute across teams (order unknown)."""
    g = [(m, 1) for m in mh] + [(m, 0) for m in ma]
    g.sort()
    for i in range(1, len(g)):
        if g[i][0] == g[i - 1][0] and g[i][1] != g[i - 1][1]:
            return None
    s = [x[1] for x in g]
    o = {}
    for R in (2, 3):
        def run(team):
            best = cur = 0
            for x in s:
                cur = cur + 1 if x == team else 0
                best = max(best, cur)
            return best
        rh, ra = run(1), run(0)
        o[f"home {R}+ goals in a row No"] = rh < R
        o[f"away {R}+ goals in a row No"] = ra < R
        o[f"any team {R}+ goals in a row No"] = max(rh, ra) < R
    lead = mx = mn = 0
    for x in s:
        lead += 1 if x else -1
        mx, mn = max(mx, lead), min(mn, lead)
    for L in (1, 2, 3):
        o[f"home lead by {L} at any time No"] = mx < L
        o[f"away lead by {L} at any time No"] = -mn < L
        o[f"any team lead by {L} at any time No"] = mx < L and -mn < L
    return o


def run(src, M):
    M = [m for m in M if m["fair"] is not None]
    lam = solve_lams(np.array([m["fair"] for m in M]))
    tr = [i for i, m in enumerate(M) if m["date"] < FT_TEST]
    sh = sum(M[i]["hh"] for i in tr) / max(1, sum(M[i]["fh"] for i in tr))
    sa = sum(M[i]["ha"] for i in tr) / max(1, sum(M[i]["fa"] for i in tr))
    print(f"[{src}] {len(M)} matches; 1H share home {sh:.3f} away {sa:.3f}", flush=True)
    for s in range(0, len(M), 2000):
        L = lam[s:s + 2000]
        P = [pmf(L[:, 0] * sh, _K), pmf(L[:, 1] * sa, _K), pmf(L[:, 0] * (1 - sh), _K), pmf(L[:, 1] * (1 - sa), _K)]
        J = np.einsum("na,nb,nc,nd->nabcd", *P).reshape(len(L), -1).astype(np.float32)
        PR = J @ EV_MAT
        pH = J @ ((A_ + C_) > (B_ + D_)).astype(np.float32)
        pA = J @ ((A_ + C_) < (B_ + D_)).astype(np.float32)
        for j, m in enumerate(M[s:s + 2000]):
            test = m["date"] >= FT_TEST
            a, b, c, d = m["hh"], m["ha"], m["fh"] - m["hh"], m["fa"] - m["ha"]
            if min(a, b, c, d) < 0:
                continue
            ev = events(a, b, c, d)
            for e, nm in enumerate(EV_NAMES):
                rec(nm, float(PR[j, e]), bool(ev[nm]), test, m["lg"])
            # Away No Bet (13): Home / Draw, void on away win
            if not m["fa"] > m["fh"]:
                pn = 1 - float(pA[j])
                rec("Away No Bet Home", float(pH[j]) / pn, m["fh"] > m["fa"], test, m["lg"])
                rec("Away No Bet Draw", 1 - float(pH[j]) / pn, m["fh"] == m["fa"], test, m["lg"])
    TM = [(i, m) for i, m in enumerate(M) if m.get("mins_h") is not None]
    if TM:
        idx = np.array([i for i, _ in TM])
        names, SP = seq_probs(lam[idx, 0], lam[idx, 1])
        k = 0
        for row, (i, m) in enumerate(TM):
            act = seq_actual(m["mins_h"], m["mins_a"])
            if act is None:
                continue
            k += 1
            for e, nm in enumerate(names):
                rec(nm, float(SP[row, e]), act[nm], m["date"] >= FT_TEST, m["lg"])
        print(f"[{src}] goal-order markets on {k} matches", flush=True)


def verdict(name):
    bands = sorted((b, v) for (n, b), v in RES.items() if n == name)
    out = {}
    for tier, bar in (("T1", .82), ("T2", .78)):
        best = None
        for start in [b for b, _ in bands]:
            sel = [(b, v) for b, v in bands if b >= start and float(b) >= 0.70]
            if not sel:
                continue
            if any(v[1] < 200 or v[0] / v[1] < bar for b, v in sel):
                continue
            tw, tn = sum(v[2] for _, v in sel), sum(v[3] for _, v in sel)
            if tn < 100 or tw / tn < bar:
                continue
            best = start
            break
        out[tier] = best
    return out, bands


def report():
    names = sorted({n for n, _ in RES})
    lines, J = [], {"markets": {}, "leagues": {}}
    for nm in names:
        v, bands = verdict(nm)
        J["markets"][nm] = {"T1_from": v["T1"], "T2_from": v["T2"],
                            "bands": {b: {"won": x[0], "n": x[1], "test_won": x[2], "test_n": x[3]} for b, x in bands}}
        tag = f"TIER1 from {v['T1']}" if v["T1"] else (f"TIER2 from {v['T2']}" if v["T2"] else "fail")
        lines.append(f"\n{nm}: {tag}")
        for b, x in bands:
            lines.append(f"   {b}  n={x[1]:6}  won {x[0] / x[1]:6.1%}   TEST n={x[3]:5} {x[2] / max(1, x[3]):6.1%}")
    for (nm, lg), (w, n) in LG.items():
        if n >= 30:
            J["leagues"][f"{nm} @ {lg}"] = [w, n]
    (HERE / "reports" / "fb_more_calib.json").write_text(json.dumps(J, indent=1))
    txt = "\n".join(lines)
    (HERE / "reports" / "fb_more_bt_out.txt").write_text(txt, encoding="utf-8")
    passed = [l for l in lines if "TIER" in l]
    print("\n".join(passed) if passed else "nothing passed")


if __name__ == "__main__":
    run("fd", load_fd())
    run("fs", fs_goal_matches(load_fs()))
    report()
