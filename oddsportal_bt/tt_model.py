"""Table tennis point model, tested on a year of SportyBet results, then valued on SportyBet's REAL archived prices.

Data: tracking/sporty_results/20/*.jsonl.gz (sporty_results_collect.py: every SportyBet table tennis result, ~1,100/day,
points per game) + archived prices (tracking/sportybet_archive, via tt_totals_bt.games()).

Model: each player has a rating r; home wins a point with chance sigmoid(r_home - r_away) (+ nothing else).
Ratings are learned ONLY from earlier matches: after each match r moves toward the observed logit of the point share
(rate K). From the point chance p, the exact distribution of the match (11-point games, deuce, best of 5 or 7)
gives P(total points < L), P(margin + hcp > 0), player totals and 1st-game markets.

Step 1  calibration on history (no prices): fixed lines, bands of model chance vs real result, TRAIN/TEST halves.
Step 2  value on real prices: archived pre-start SportyBet prices; a bet = model chance x price >= MIN_VALUE.
        Reports n, win rate, return per unit and its +-2 standard errors. Too few games -> says so.
    python tt_model.py [--k=0.08] [--min-value=1.05] [--min-n=30]
"""
import bisect, collections, glob, gzip, json, math, re, sys
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).parent
HIST = HERE.parent / "tracking" / "sporty_results" / "20"
arg = lambda k, d: next((type(d)(a.split("=", 1)[1]) for a in sys.argv if a.startswith(f"--{k}=")), d)
K = arg("k", 0.0)                 # 0 = tune on the first 3 months
MIN_VALUE = arg("min-value", 1.05)
MIN_N = arg("min-n", 30)          # prior matches each player needs
SHRINK = arg("shrink", 1.0)       # multiply the rating gap (fixes over-confidence; fit on history)


def load_hist():
    out = []
    for f in sorted(HIST.glob("*.jsonl.gz")):
        for l in gzip.open(f, "rt", encoding="utf-8"):
            r = json.loads(l)
            gs = r.get("gameScore") or []
            try:
                sets = [tuple(int(x) for x in g.split(":")) for g in gs]
            except ValueError:
                continue
            if not sets or r.get("matchStatus") != "Ended":
                continue
            # walkovers / abandoned: every game must be a finished 11-point game
            if not all(max(x, y) >= 11 and abs(x - y) >= 2 and (max(x, y) == 11 or abs(x - y) == 2) for x, y in sets):
                continue
            hg = sum(x > y for x, y in sets); ag = len(sets) - hg
            if max(hg, ag) not in (3, 4) or min(hg, ag) >= max(hg, ag):
                continue
            tour = ((r.get("sport") or {}).get("category") or {}).get("tournament", {}).get("name", "?")
            out.append({"eid": r["eventId"], "t": r["estimateStartTime"], "h": r["homeTeamName"], "a": r["awayTeamName"],
                        "tour": tour, "sets": sets})
    out.sort(key=lambda r: r["t"])
    return out


# ---------- exact match distribution for point chance p ----------
@lru_cache(maxsize=None)
def game_dist(pq):
    """{(home pts, away pts): prob} for one game to 11, win by 2; pq = p rounded"""
    p = pq / 1000; q = 1 - p
    d = {}
    for k in range(10):
        d[(11, k)] = math.comb(10 + k, k) * p ** 11 * q ** k
        d[(k, 11)] = math.comb(10 + k, k) * q ** 11 * p ** k
    dd = math.comb(20, 10) * p ** 10 * q ** 10
    for j in range(25):
        d[(12 + j, 10 + j)] = dd * (2 * p * q) ** j * p * p
        d[(10 + j, 12 + j)] = dd * (2 * p * q) ** j * q * q
    return d


@lru_cache(maxsize=None)
def match_dist(pq, best_of=5):
    """{(home pts, away pts, home games, away games): prob} at the end of the match"""
    need = best_of // 2 + 1
    g = game_dist(pq)
    states = {(0, 0, 0, 0): 1.0}
    done = collections.defaultdict(float)
    while states:
        nxt = collections.defaultdict(float)
        for (hp, ap, hg, ag), pr in states.items():
            for (x, y), pg in g.items():
                s = (hp + x, ap + y, hg + (x > y), ag + (y > x))
                if s[2] == need or s[3] == need:
                    done[s] += pr * pg
                else:
                    nxt[s] += pr * pg
        states = {k: v for k, v in nxt.items() if v > 1e-12}
    return dict(done)


def pq_of(p):
    return min(max(2 * int(round(p * 500)), 150), 850)     # steps of 0.002


@lru_cache(maxsize=None)
def tails(pq, best_of, first_game):
    """per quantity (total, margin, home, away): {value: P(X > value)} -- computed once per point chance"""
    if first_game:
        dist = list(game_dist(pq).items())
    else:
        dist = [((hp, ap), v) for (hp, ap, _, _), v in match_dist(pq, best_of).items()]
    tot = sum(v for _, v in dist)
    out = {}
    for q, f in (("total", lambda h, a: h + a), ("margin", lambda h, a: h - a), ("home", lambda h, a: h), ("away", lambda h, a: a)):
        c = collections.defaultdict(float)
        for (h, a), v in dist:
            c[f(h, a)] += v / tot
        vals = sorted(c)
        acc = 0.0; gt = {}
        for x in reversed(vals):
            gt[x] = acc          # P(X > x)
            acc += c[x]
        out[q] = (vals, [gt[x] for x in vals], acc)
    return out


def p_greater(t, L):
    """P(X > L) for a non-integer line L"""
    vals, gt, _ = t
    i = bisect.bisect_right(vals, L) - 1
    if i < 0:
        return 1.0
    return gt[i]


def prob(mid, side, spec, p, best_of=5):
    """model chance that an outcome wins (void-free markets only)"""
    sp = dict(x.split("=") for x in (spec or "").split("|") if "=" in x)
    T = tails(pq_of(p), best_of, mid in ("247", "246", "900106", "900107"))
    if mid in ("238", "247", "900103", "900104", "900106", "900107"):
        q = {"238": "total", "247": "total", "900103": "home", "900104": "away", "900106": "home", "900107": "away"}[mid]
        over = p_greater(T[q], float(sp["total"]))
        return over if side == "Over" else 1 - over if side == "Under" else None
    if mid in ("237", "246"):
        home = p_greater(T["margin"], -float(sp["hcp"]))          # margin + hcp > 0
        return home if side == "Home" else 1 - home if side == "Away" else None
    return None


# ---------- ratings ----------
def logit(x):
    x = min(max(x, 0.2), 0.8)
    return math.log(x / (1 - x))


def sweep(hist, k, hook=None):
    """walk matches in time order; hook(match, p_home_point, n_h, n_a) sees ratings from EARLIER matches only"""
    r = collections.defaultdict(float); n = collections.Counter()
    sq = 0.0; cnt = 0
    for m in hist:
        h, a = m["h"], m["a"]
        d = r[h] - r[a]
        p = 1 / (1 + math.exp(-d * SHRINK))
        if hook:
            hook(m, p, n[h], n[a])
        if m.get("sets"):
            hp = sum(x for x, _ in m["sets"]); ap = sum(y for _, y in m["sets"])
            obs = logit(hp / (hp + ap))
            if n[h] >= MIN_N and n[a] >= MIN_N:
                sq += (obs - d) ** 2; cnt += 1
            e = obs - d
            r[h] += k * e; r[a] -= k * e
            n[h] += 1; n[a] += 1
    return sq / max(cnt, 1)


def tune(hist):
    t0 = hist[0]["t"]; part = [m for m in hist if m["t"] < t0 + 92 * 86400e3]
    best = min((sweep(part, k), k) for k in (0.02, 0.04, 0.06, 0.08, 0.12, 0.16))
    print(f"tuned K={best[1]} (mean sq logit error {best[0]:.4f}) on the first 3 months ({len(part)} matches)")
    return best[1]


def bo(m):
    hg = sum(x > y for x, y in m["sets"]); ag = sum(y > x for x, y in m["sets"])
    return 7 if max(hg, ag) == 4 else 5


# ---------- step 1: calibration on history ----------
def calibration(hist, k):
    LINES = [("238", "Under", "total=72.5"), ("238", "Under", "total=74.5"), ("238", "Under", "total=76.5"),
             ("238", "Under", "total=78.5"), ("237", "Home", "hcp=-4.5"), ("237", "Home", "hcp=-2.5"),
             ("237", "Home", "hcp=2.5"), ("247", "Under", "total=18.5"), ("246", "Home", "hcp=-1.5")]
    cut = hist[len(hist) // 2]["t"]
    rows = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0.0, 0, 0, 0]))

    def hook(m, p, nh, na):
        if nh < MIN_N or na < MIN_N or bo(m) != 5:
            return
        hp = sum(x for x, _ in m["sets"]); ap = sum(y for _, y in m["sets"]); g1 = m["sets"][0]
        for mid, side, spec in LINES:
            pr = prob(mid, side, spec, p)
            L = float(spec.split("=")[1])
            if mid == "238": won = hp + ap < L
            elif mid == "247": won = sum(g1) < L
            elif mid == "237": won = hp - ap + L > 0
            else: won = g1[0] - g1[1] + L > 0
            b = rows[(mid, side, spec)][min(int(pr * 10), 9)]
            b[0] += 1; b[1] += pr; b[2] += won
            if m["t"] < cut: b[3] += won
            else: b[4] += won
    sweep(hist, k, hook)
    print("\n=== STEP 1: is the model right? (history, no prices; best-of-5; both players >= %d earlier matches)" % MIN_N)
    worst = 0
    for key in sorted(rows):
        print(f"-- {key[0]} {key[1]} {key[2]}")
        for b in sorted(rows[key]):
            n, sp, w, _, _ = rows[key][b]
            if n < 200:
                continue
            worst = max(worst, abs(w / n - sp / n))
            print(f"   model {b / 10:.1f}-{b / 10 + .1:.1f}: n={n:6d} model {sp / n:6.1%}  real {w / n:6.1%}  gap {100 * (w - sp) / n:+5.1f} pts")
    print(f"largest gap between model and real: {100 * worst:.1f} points")


# ---------- step 2: value at SportyBet's real prices ----------
def value(hist, k):
    import tt_totals_bt as tb
    g = tb.games()
    res = tb.load_results()
    known = {m["eid"] for m in hist}
    extra = []
    for eid, r in g.items():               # archived games after the history file ends
        if eid not in known:
            extra.append({"eid": eid, "t": r["start"], "h": r["home"], "a": r["away"], "tour": r["tour"],
                          "sets": [tuple(s) for s in res[eid]] if eid in res else None})
    allm = sorted(hist + extra, key=lambda m: m["t"])
    hmap = {m["eid"]: m for m in hist}
    bets = []

    def hook(m, p, nh, na):
        eid = m["eid"]
        if eid not in g:
            return
        sets = m.get("sets") or (res.get(eid) and [tuple(s) for s in res[eid]])
        if not sets or nh < MIN_N or na < MIN_N:
            return
        best_of = 7 if max(sum(x > y for x, y in sets), sum(y > x for x, y in sets)) == 4 else 5
        for mk in g[eid]["markets"]:
            mid = str(mk["id"])
            if mid not in ("238", "237", "247", "246", "900103", "900104", "900106", "900107"):
                continue
            outs = [o for o in mk["outcomes"] if float(o.get("odds") or 0) > 1]
            if len(outs) != 2:
                continue
            fair = sum(1 / float(o["odds"]) for o in outs)
            for o in outs:
                side = o["desc"].split(" ")[0]
                pr = prob(mid, side, mk.get("specifier"), p, best_of)
                if pr is None:
                    continue
                w = tb.settle(mid, mk.get("specifier"), o["desc"], sets, g[eid]["home"], g[eid]["away"])
                if w is None:
                    continue
                bets.append({"t": m["t"], "eid": eid, "tour": m["tour"], "mid": mid, "side": side, "odds": float(o["odds"]),
                             "model": pr, "sb": 1 / float(o["odds"]) / fair, "won": w})
    sweep(allm, k, hook)
    n_games = len({b["eid"] for b in bets})
    print(f"\n=== STEP 2: value at SportyBet's real prices ({n_games} archived games with both players rated, "
          f"{len(bets)} priced outcomes)")
    # is the model closer to the truth than SportyBet? (log loss on all priced outcomes)
    ll = lambda key: -sum(math.log(max(min(b[key] if b["won"] else 1 - b[key], 1 - 1e-6), 1e-6)) for b in bets) / len(bets)
    print(f"log loss (lower = better)  model {ll('model'):.4f}   SportyBet no-margin {ll('sb'):.4f}")
    cut = sorted(b["t"] for b in bets)[len(bets) // 2]
    for mv in (1.00, 1.02, 1.05, 1.10, 1.15):
        S = [b for b in bets if b["model"] * b["odds"] >= mv]
        report(f"model x price >= {mv:.2f}", S, cut)
    print("\nby market (model x price >= %.2f):" % MIN_VALUE)
    by = collections.defaultdict(list)
    for b in bets:
        if b["model"] * b["odds"] >= MIN_VALUE:
            by[(b["mid"], b["side"])].append(b)
    for key in sorted(by):
        report(f"{key[0]} {key[1]}", by[key], cut)
    print("\nby league (model x price >= %.2f):" % MIN_VALUE)
    by = collections.defaultdict(list)
    for b in bets:
        if b["model"] * b["odds"] >= MIN_VALUE:
            by[b["tour"]].append(b)
    for key in sorted(by, key=lambda x: -len(by[x])):
        report(key[:30], by[key], cut)
    json.dump(bets, gzip.open(HERE.parent / "tracking" / "tt" / "tt_model_bets.json.gz", "wt", encoding="utf-8"))


def report(name, S, cut):
    n = len(S)
    if not n:
        print(f"  {name:34} n=0"); return
    rets = [b["odds"] if b["won"] else 0 for b in S]
    mean = sum(rets) / n
    sd = (sum((x - mean) ** 2 for x in rets) / max(n - 1, 1)) ** .5
    se = sd / n ** .5
    tr = [b for b in S if b["t"] < cut]; te = [b for b in S if b["t"] >= cut]
    rr = lambda X: f"{sum(b['odds'] for b in X if b['won']) / len(X):.3f}({len(X)})" if X else "-"
    verdict = ("NOT ENOUGH DATA" if n < 200 else "EDGE" if mean - 2 * se > 1 else "NO EDGE" if mean + 2 * se < 1
               else "UNPROVEN")
    print(f"  {name:34} n={n:5d} won {sum(b['won'] for b in S) / n:6.1%}  model {sum(b['model'] for b in S) / n:6.1%}"
          f"  avg @{sum(b['odds'] for b in S) / n:5.2f}  return {mean:5.3f} +-{2 * se:5.3f}  TRAIN {rr(tr)} TEST {rr(te)}  {verdict}")


def main():
    hist = load_hist()
    print(f"{len(hist)} SportyBet table tennis results, {len({m['h'] for m in hist} | {m['a'] for m in hist})} players")
    k = K or tune(hist)
    calibration(hist, k)
    value(hist, k)


if __name__ == "__main__":
    main()
