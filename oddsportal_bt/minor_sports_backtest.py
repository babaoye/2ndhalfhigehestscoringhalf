"""Backtest of the only SportyBet markets that are priced short (1.20-1.45) in TABLE TENNIS, SNOOKER and FUTSAL.

What SportyBet actually offers (checked 21 Dec 2026: live API + tracking/sportybet_archive 20-21 Dec):
  table tennis  186 Winner (favourite 1.20-1.45 in ~25% of games); 245 1st game winner (almost never short);
                247 1st game total points: Over 17.5 and Under 19.5 at ~1.40 on almost every game (18.5 is ~1.8/1.8);
                246 1st game point handicap: +2.5 / +3.5 for either player at 1.32-1.45.
                237 point handicap, 238 total points: one ~50/50 line each, never short -> not tested.
  snooker       186 Winner (favourite sometimes 1.20-1.45); 494 total frames: one ~50/50 line, EXCEPT best-of-5
                (Championship League): Under 4.5 at ~1.42; 493 frame handicap one ~50/50 line; 499 1st frame (no
                frame-by-frame data -> not testable).
  futsal        1 1X2 (regular time; favourite sometimes 1.17-1.30); 18 Over/Under one ~50/50 line -> not tested.

Settlement rules (sportybet.com/ng/help?nav=sports, saved copy read 21 Dec 2026):
  table tennis  "If a player retires all undecided markets are considered void"; unfinished match -> undecided void.
  snooker       retirement or disqualification -> undecided markets void; unfinished match -> void.
  futsal        all markets regular time only (1X2 "Overtime not included").
  So: retired / walkover / awarded matches are dropped; futsal is settled on the two halves only.

Data: tracking/fs_sports/fs_sports.db (Flashscore, collect_fs_sports.py). Identity = Flashscore player/team id
(home_id / away_id; home_pid is a per-match participant id and is NOT used).
  table tennis  167k finished best-of-5 matches, Setka Cup / TT Cup / Czech Liga Pro, Mar 2020 - 9 Jun 2024.
                Flashscore STOPPED carrying these leagues on 9 Jun 2024, so there are no current ratings.
  snooker       36.3k usable matches, seasons 2016-2026 (older seasons added 21 Dec 2026 with
                `collect_fs_sports.py collect --sport snooker --from 2016`); frames won only, no frame order.
  futsal        10.7k usable matches, 5 leagues (Russia, Spain, Japan, Portugal, Czechia), 2016-2026 (same --from 2016).

Models (prior matches only, one pass in time order; TRAIN = earliest 65% of each sport, TEST = latest 35%):
  table tennis  Elo on match results (K chosen on TRAIN log-loss). Winner fav = Elo chance. 1st-game markets:
                chance = TRAIN frequency of the outcome for the same Elo favourite-chance bin (width 0.025).
  snooker       frame Elo (rating gap -> chance to win one frame, updated on frames won); frames treated as
                independent -> match-win chance and the chance of no deciding frame for race-to-N.
  futsal        team goal ratings (exp. weighted attack/defence, home edge, league mean) -> Poisson regular-time
                score grid -> favourite win (draw loses).

Output: reports/minor_sports_calib.json  {"calib": {market: {band: [won, n]}, market+" TEST": {...}},
        "params": {...}, "check": {...}, "sportybet": {...}}
  python minor_sports_backtest.py
"""
import collections, json, math, sqlite3
from pathlib import Path

HERE = Path(__file__).resolve().parent
DB = HERE.parent / "tracking" / "fs_sports" / "fs_sports.db"
OUT = HERE / "reports" / "minor_sports_calib.json"
BANDS = ["0.70", "0.75", "0.80", "0.85", "0.90+"]
TRAIN_FRAC = 0.65


def band(p):
    if p < 0.70:
        return None
    if p >= 0.90:
        return "0.90+"
    return f"{math.floor(p * 20) / 20:.2f}"


def rows(sport, extra=""):
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    q = ("select event_id, comp, comp_name, stage, ts, home, away, home_id, away_id, home_score, away_score, home_reg, "
         "away_reg, periods, status, raw from matches where sport=? " + extra + " order by ts, event_id")
    return c.execute(q, (sport,)).fetchall()


def slugs(raw):
    """full-name slugs of both sides from the raw Flashscore record (WU home, WV away)"""
    kv = {}
    parts = (raw or "").split("\u00ac")
    for p in parts:
        if "\u00f7" in p:
            k, v = p.split("\u00f7", 1)
            kv.setdefault(k, v)
    return kv.get("WU", ""), kv.get("WV", "")


class Cal:
    def __init__(self):
        self.c = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0]))

    def add(self, market, p, won, test):
        b = band(p)
        if b is None:
            return
        for m in (market, market + " TEST") if test else (market,):
            self.c[m][b][0] += int(won)
            self.c[m][b][1] += 1

    def dump(self):
        return {m: {b: v for b, v in sorted(d.items())} for m, d in self.c.items()}


def threshold(C, market, need=0.82):
    """lowest band from which EVERY band up wins >= need with n >= 200, and the TEST games of those bands pooled
    number >= 100 and win >= need (project pass rule). Bands with NO games at all (e.g. 0.90+ where the model never
    goes that high) are skipped; a band with 1-199 games blocks the market."""
    A, T = C.get(market, {}), C.get(market + " TEST", {})
    for i, b in enumerate(BANDS):
        up = [x for x in BANDS[i:] if A.get(x, [0, 0])[1] > 0]   # a band no game ever reached cannot hold a leg
        if not up or up[0] != b:
            continue
        if all(A.get(x, [0, 0])[1] >= 200 and A[x][0] / A[x][1] >= need for x in up):
            tw, tn = sum(T.get(x, [0, 0])[0] for x in up), sum(T.get(x, [0, 0])[1] for x in up)
            if tn >= 100 and tw / tn >= need:
                return b
    return None


# ----------------------------------------------------------------------------------------------- table tennis
TT_BIN = 0.025
TT_MARKETS = {  # name -> f(fav points, dog points) for game 1
    "g1 fav wins": lambda f, d: f > d,  # f/d = game-1 points of the Elo favourite / underdog
    "g1 total Under 19.5": lambda f, d: f + d <= 19,
    "g1 total Over 17.5": lambda f, d: f + d >= 18,
    "g1 fav +2.5": lambda f, d: d - f <= 2,
    "g1 dog +2.5": lambda f, d: f - d <= 2,
    "g1 fav +3.5": lambda f, d: d - f <= 3,
    "g1 dog +3.5": lambda f, d: f - d <= 3,
}


def tt_clean():
    out, seen, chk = [], set(), collections.Counter()
    for r in rows("table-tennis"):
        eid, comp, cname, stage, ts, h, a, hid, aid, hs, as_, hr, ar, per, st, raw = r
        if st != "finished":
            chk["dropped status " + st] += 1; continue
        try:
            p = json.loads(per or "[]")
        except ValueError:
            p = []
        if not p or not hid or not aid or hid == aid:
            chk["dropped no set scores / ids"] += 1; continue
        hw, aw = sum(x[0] > x[1] for x in p), sum(x[1] > x[0] for x in p)
        g1ok = p[0][0] is not None and max(p[0]) >= 11 and (abs(p[0][0] - p[0][1]) >= 2)
        if (hw, aw) != (hs, as_) or max(hs, as_) != 3 or not g1ok:
            chk["dropped sets do not add up / not best of 5"] += 1; continue
        k = (ts, tuple(sorted((hid, aid))))
        if k in seen:
            chk["dropped duplicate"] += 1; continue
        seen.add(k)
        out.append((ts, comp, hid, aid, hs > as_, p[0]))
    chk["kept"] = len(out)
    return out, dict(chk)


def tt_elo(data, K, upto=None):
    """yields (index, p_home, n_home, n_away) using ratings from prior matches only; returns final ratings"""
    R, N = collections.defaultdict(lambda: 1500.0), collections.Counter()
    res = []
    for i, (ts, comp, h, a, hwin, g1) in enumerate(data):
        p = 1 / (1 + 10 ** ((R[a] - R[h]) / 400))
        res.append((p, N[h], N[a]))
        d = K * ((1 if hwin else 0) - p)
        R[h] += d; R[a] -= d; N[h] += 1; N[a] += 1
    return res, R, N


def table_tennis(cal, params, check):
    data, chk = tt_clean()
    check["table-tennis"] = chk
    cut = int(len(data) * TRAIN_FRAC)
    check["table-tennis"]["test_from"] = data[cut][0]
    best = None
    for K in (6, 8, 12, 16, 24, 32):
        res, _, _ = tt_elo(data, K)
        ll = n = 0
        for (p, nh, na), row in zip(res[:cut], data[:cut]):
            if nh >= 20 and na >= 20:
                y = row[4]; q = min(max(p, 1e-6), 1 - 1e-6)
                ll -= math.log(q if y else 1 - q); n += 1
        if best is None or ll / n < best[1]:
            best = (K, ll / n)
    K = best[0]
    params["table-tennis"] = {"K": K, "train_logloss": round(best[1], 4), "min_prior_matches": 20}
    res, _, _ = tt_elo(data, K)
    # TRAIN frequencies per favourite-chance bin
    freq = collections.defaultdict(lambda: [0, 0])
    for i in range(cut):
        p, nh, na = res[i]
        if nh < 20 or na < 20:
            continue
        ts, comp, h, a, hwin, g1 = data[i]
        pf = max(p, 1 - p)
        f, d = (g1[0], g1[1]) if p >= 0.5 else (g1[1], g1[0])
        b = min(int((pf - 0.5) / TT_BIN), int(0.5 / TT_BIN) - 1)
        for m, fn in TT_MARKETS.items():
            freq[(m, b)][0] += fn(f, d); freq[(m, b)][1] += 1
    nb = int(0.5 / TT_BIN)
    table = {}
    for m in TT_MARKETS:   # bins with < 500 TRAIN games are pooled with every bin above them (no noisy top bins)
        v = []
        for b in range(nb):
            w, n = freq[(m, b)]
            if n < 500:
                w, n = sum(freq[(m, x)][0] for x in range(b, nb)), sum(freq[(m, x)][1] for x in range(b, nb))
            v.append((w + 1) / (n + 2))
        table[m] = v
    params["table-tennis"]["g1_bin_n"] = [freq[("g1 fav wins", b)][1] for b in range(nb)]
    params["table-tennis"]["g1_table"] = {m: [round(x, 4) for x in v] for m, v in table.items()}
    params["table-tennis"]["g1_bin"] = TT_BIN
    calib_check = collections.defaultdict(lambda: [0, 0, 0.0])
    for i in range(len(data)):
        p, nh, na = res[i]
        if nh < 20 or na < 20:
            continue
        ts, comp, h, a, hwin, g1 = data[i]
        test = i >= cut
        pf = max(p, 1 - p)
        favwin = hwin if p >= 0.5 else not hwin
        cal.add("tt winner fav", pf, favwin, test)
        if test:
            cb = band(pf) or "<0.70"; calib_check[cb][0] += favwin; calib_check[cb][1] += 1; calib_check[cb][2] += pf
        f, d = (g1[0], g1[1]) if p >= 0.5 else (g1[1], g1[0])
        b = min(int((pf - 0.5) / TT_BIN), int(0.5 / TT_BIN) - 1)
        for m, fn in TT_MARKETS.items():
            cal.add("tt " + m, table[m][b], fn(f, d), test)
    check["table-tennis"]["winner_fav_TEST_mean_model_vs_real"] = {
        b: [round(v[2] / v[1], 3), round(v[0] / v[1], 3), v[1]] for b, v in sorted(calib_check.items())}


# ----------------------------------------------------------------------------------------------- snooker
def race(p, N):
    """frames iid with chance p for player A, first to N: (P A wins, P no deciding frame, {total: prob})"""
    q = 1 - p
    dist = {}
    for k in range(N):
        c = math.comb(N - 1 + k, k)
        dist[N + k] = c * (p ** N * q ** k + q ** N * p ** k)
    win = sum(math.comb(N - 1 + k, k) * p ** N * q ** k for k in range(N))
    return win, dist


def sn_clean():
    out, chk = [], collections.Counter()
    for r in rows("snooker"):
        eid, comp, cname, stage, ts, h, a, hid, aid, hs, as_, hr, ar, per, st, raw = r
        if st != "finished":
            chk["dropped status " + st] += 1; continue
        if hs is None or as_ is None or not hid or not aid:
            chk["dropped no score"] += 1; continue
        if "shoot-out" in comp or "shoot" in (cname or "").lower() or "6 red" in (cname or "").lower():
            chk["dropped Shoot-Out / 6-red"] += 1; continue
        if hs == as_:
            chk["kept for ratings only: drawn (best-of-4 group) match"] += 1
            out.append((ts, cname, hid, aid, hs, as_, None)); continue
        N = max(hs, as_)
        if N > 18:
            chk["dropped odd format"] += 1; continue
        out.append((ts, cname, hid, aid, hs, as_, N))
    chk["kept"] = len(out)
    return out, dict(chk)


def sn_ratings(data, K):
    R, M = collections.defaultdict(lambda: 0.0), collections.Counter()
    res = []
    for ts, cname, h, a, hs, as_, N in data:
        e = 1 / (1 + 10 ** ((R[a] - R[h]) / 400))
        res.append((e, M[h], M[a]))
        d = K * (hs - e * (hs + as_))
        R[h] += d; R[a] -= d; M[h] += 1; M[a] += 1
    return res, R, M


def snooker(cal, params, check):
    data, chk = sn_clean()
    check["snooker"] = chk
    cut = int(len(data) * TRAIN_FRAC)
    check["snooker"]["test_from"] = data[cut][0]
    best = None
    for K in (1, 2, 3, 4, 6, 8):
        res, _, _ = sn_ratings(data, K)
        ll = n = 0
        for (e, mh, ma), row in zip(res[:cut], data[:cut]):
            if row[6] and mh >= 10 and ma >= 10:
                w, _ = race(e, row[6]); w = min(max(w, 1e-6), 1 - 1e-6)
                ll -= math.log(w if row[4] > row[5] else 1 - w); n += 1
        if best is None or ll / n < best[1]:
            best = (K, ll / n)
    K = best[0]
    params["snooker"] = {"K": K, "train_logloss": round(best[1], 4), "min_prior_matches": 10}
    res, _, _ = sn_ratings(data, K)
    cc = collections.defaultdict(lambda: [0, 0, 0.0])
    for i, ((e, mh, ma), row) in enumerate(zip(res, data)):
        ts, cname, h, a, hs, as_, N = row
        if not N or mh < 10 or ma < 10:
            continue
        test = i >= cut
        w, dist = race(e, N)
        pf = max(w, 1 - w)
        favwin = (hs > as_) == (w >= 0.5)
        cal.add("snooker winner fav", pf, favwin, test)
        if test:
            cb = band(pf) or "<0.70"; cc[cb][0] += favwin; cc[cb][1] += 1; cc[cb][2] += pf
        if N >= 2:
            pu = 1 - dist[2 * N - 1]           # Under (2N-1)-0.5 = no deciding frame
            cal.add("snooker total frames Under decider", pu, hs + as_ < 2 * N - 1, test)
            if N == 3:
                cal.add("snooker best-of-5 Under 4.5", pu, hs + as_ < 5, test)
    check["snooker"]["winner_fav_TEST_mean_model_vs_real"] = {
        b: [round(v[2] / v[1], 3), round(v[0] / v[1], 3), v[1]] for b, v in sorted(cc.items())}


# ----------------------------------------------------------------------------------------------- futsal
def fu_clean():
    out, chk = [], collections.Counter()
    for r in rows("futsal"):
        eid, comp, cname, stage, ts, h, a, hid, aid, hs, as_, hr, ar, per, st, raw = r
        if st not in ("finished", "after_ot", "after_pens_or_shootout"):
            chk["dropped status " + st] += 1; continue
        try:
            p = json.loads(per or "[]")
        except ValueError:
            p = []
        if len(p) < 2 or any(x[0] is None or x[1] is None for x in p[:2]):
            chk["dropped no half scores"] += 1; continue
        rh, ra = p[0][0] + p[1][0], p[0][1] + p[1][1]
        if (hr, ar) != (rh, ra):
            chk["dropped halves != regular-time score"] += 1; continue
        if st == "finished" and (rh, ra) != (hs, as_):
            chk["dropped halves != final"] += 1; continue
        if st != "finished" and rh != ra:
            chk["dropped extra time after non-draw"] += 1; continue
        out.append((ts, comp, hid, aid, rh, ra))
    chk["kept"] = len(out)
    return out, dict(chk)


def pois(k, lam):
    return math.exp(-lam) * lam ** k / math.factorial(k)


def fu_probs(lh, la):
    ph = pd = pa = 0.0
    for i in range(25):
        for j in range(25):
            x = pois(i, lh) * pois(j, la)
            if i > j: ph += x
            elif i == j: pd += x
            else: pa += x
    return ph, pd, pa


class FutsalState:
    def __init__(self, decay):
        self.decay = decay
        self.att = collections.defaultdict(lambda: [0.0, 0.0])   # weighted goals scored, weight
        self.dfn = collections.defaultdict(lambda: [0.0, 0.0])   # weighted goals conceded, weight
        self.lg = collections.defaultdict(lambda: [0.0, 0.0, 0.0])  # comp: home goals, away goals, games (weighted)
        self.n = collections.Counter()

    def lam(self, comp, h, a):
        L = self.lg[comp]
        if L[2] < 30:
            return None
        mh, ma = L[0] / L[2], L[1] / L[2]
        mean = (mh + ma) / 2

        def r(d, t, prior=5.0):
            s, w = d[t]
            return (s + prior * mean) / (w + prior) / mean
        return mh * r(self.att, h) * r(self.dfn, a), ma * r(self.att, a) * r(self.dfn, h)

    def update(self, comp, h, a, gh, ga):
        for d in (self.att, self.dfn):
            for t in (h, a):
                d[t][0] *= self.decay; d[t][1] *= self.decay
        self.att[h][0] += gh; self.att[h][1] += 1; self.att[a][0] += ga; self.att[a][1] += 1
        self.dfn[h][0] += ga; self.dfn[h][1] += 1; self.dfn[a][0] += gh; self.dfn[a][1] += 1
        L = self.lg[comp]
        L[0] = L[0] * 0.995 + gh; L[1] = L[1] * 0.995 + ga; L[2] = L[2] * 0.995 + 1
        self.n[h] += 1; self.n[a] += 1


def fu_run(data, decay):
    S = FutsalState(decay)
    res = []
    for ts, comp, h, a, gh, ga in data:
        lam = S.lam(comp, h, a) if S.n[h] >= 8 and S.n[a] >= 8 else None
        res.append(fu_probs(*lam) if lam else None)
        S.update(comp, h, a, gh, ga)
    return res, S


def futsal(cal, params, check):
    data, chk = fu_clean()
    check["futsal"] = chk
    cut = int(len(data) * TRAIN_FRAC)
    check["futsal"]["test_from"] = data[cut][0]
    best = None
    for decay in (0.85, 0.9, 0.95, 0.97):
        res, _ = fu_run(data, decay)
        ll = n = 0
        for pr, row in zip(res[:cut], data[:cut]):
            if pr:
                y = 0 if row[4] > row[5] else 1 if row[4] == row[5] else 2
                ll -= math.log(max(pr[y], 1e-6)); n += 1
        if best is None or ll / n < best[1]:
            best = (decay, ll / n)
    params["futsal"] = {"decay": best[0], "train_logloss_1x2": round(best[1], 4), "min_prior_matches": 8,
                        "leagues": sorted({r[1] for r in data})}
    res, _ = fu_run(data, best[0])
    cc = collections.defaultdict(lambda: [0, 0, 0.0])
    for i, (pr, row) in enumerate(zip(res, data)):
        if not pr:
            continue
        test = i >= cut
        ph, pd, pa = pr
        if ph >= pa:
            cal.add("futsal 1X2 fav (regular time)", ph, row[4] > row[5], test); pf, w = ph, row[4] > row[5]
        else:
            cal.add("futsal 1X2 fav (regular time)", pa, row[5] > row[4], test); pf, w = pa, row[5] > row[4]
        cal.add("futsal DC fav or draw", max(ph, pa) + pd, (row[4] >= row[5]) if ph >= pa else (row[5] >= row[4]), test)
        if test:
            cb = band(pf) or "<0.70"; cc[cb][0] += w; cc[cb][1] += 1; cc[cb][2] += pf
    check["futsal"]["fav_TEST_mean_model_vs_real"] = {
        b: [round(v[2] / v[1], 3), round(v[0] / v[1], 3), v[1]] for b, v in sorted(cc.items())}


def main():
    cal, params, check = Cal(), {}, {}
    table_tennis(cal, params, check)
    snooker(cal, params, check)
    futsal(cal, params, check)
    C = cal.dump()
    verdict = {}
    for m in sorted(k for k in C if not k.endswith(" TEST")):
        t1, t2 = threshold(C, m, .82), threshold(C, m, .78)
        verdict[m] = {"tier1_from": t1, "tier2_from": t2}
        print(f"\n== {m}: Tier 1 from {t1}, Tier 2 from {t2}")
        for b in BANDS:
            w, n = C[m].get(b, [0, 0]); tw, tn = C.get(m + " TEST", {}).get(b, [0, 0])
            if n:
                print(f"   {b:6} all {w / n:6.1%} n={n:6}   TEST {tw / tn if tn else 0:6.1%} n={tn}")
    print(json.dumps(check, indent=1))
    OUT.write_text(json.dumps({"calib": C, "verdict": verdict, "params": params, "check": check,
                               "bands": BANDS, "train_frac": TRAIN_FRAC}, indent=1))
    print("wrote", OUT)


if __name__ == "__main__":
    main()
