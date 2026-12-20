"""DATA_GAPS section A: test every untested SportyBet market we can settle from data ALREADY on disk.

FOOTBALL (goal markets): market-implied Poisson. For each match, solve home/away goal rates that reproduce the
  fair (de-vigged) 1X2 and Over 2.5 prices, split each into halves (1st-half share fitted on train), and price:
  Double Chance, Asian Handicap +1.5, Win Either Half, Both Halves Under 1.5 / Over 0.5, 2nd-half team and match goals,
  Win to Nil No, Team to Score in Both Halves No, GG/NG, Multigoals, and (FootyStats goal minutes) early-goal windows.
  Run on football-data.co.uk (avg prices, ~53k) AND FootyStats (31.8k, has goal minutes).
FOOTBALL (stats): FootyStats team form (last 10 league games), OLS fitted on train only:
  total shots, 2nd-half bookings, booking points (yellow 10 / red 25), and "most corners / shots / SOT / fouls" (1X2).
TENNIS: set markets from the fair match price (Pinnacle de-vigged): favourite 1st set, underdog/fav to win a set,
  total sets, and 1st-set total games (train frequency table by set-strength band).
HOCKEY: period totals, GG and Asian Handicap +1.5 (regular time) from our hockey form model; Double Chance from odds.

TEST = matches from 2025-07-01 (football, hockey) / 2023-01-01 (tennis). Never used to fit anything.
Pass rule (Tier 1): model 0.80+ band wins >= 82% with n >= 200, AND the TEST part alone >= 82%.

  python gaps_backtest.py [football|tennis|hockey]   -> reports/gaps_calib.json + reports/gaps_backtest_out.txt
"""
import collections, csv, datetime as dt, glob, io, json, math, re, sqlite3, statistics as S, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
TR = HERE.parent / "tracking"
OUT = HERE / "reports" / "gaps_calib.json"
FT_TEST = dt.datetime(2025, 7, 1)
RES = collections.defaultdict(lambda: [0, 0])  # (key, band) -> [won, n]


def band(p):
    return "0.90+" if p >= .90 else f"{math.floor(p * 20) / 20:.2f}"


def rec(sport, ev, p, won, part, lg=None):
    if p < 0.70 or won is None:
        return
    b = band(p)
    for k in (f"{sport} | {ev}", f"{sport} | {ev} {part}"):
        RES[(k, b)][0] += won; RES[(k, b)][1] += 1
    if lg:
        k = (f"{sport} @ {lg} | {ev}", "0.80+" if p >= .80 else "0.70")
        RES[k][0] += won; RES[k][1] += 1


def pmf(lam, K=8):
    """(N,K) Poisson pmf, last column = tail K-1+."""
    lam = np.asarray(lam)[:, None]
    k = np.arange(K)[None, :]
    lg = np.vectorize(math.lgamma)(k + 1.0)
    p = np.exp(-lam + k * np.log(np.maximum(lam, 1e-9)) - lg)
    p[:, -1] = 1 - p[:, :-1].sum(1)
    return np.clip(p, 0, 1)


# ---------------------------------------------------------------- football: market-implied goal model
_T = np.arange(0.8, 5.0, 0.025)
_R = np.arange(0.05, 0.951, 0.005)
_GT, _GR = [g.ravel() for g in np.meshgrid(_T, _R, indexing="ij")]


def _grid():
    ph, pa = pmf(_GT * _GR, 13), pmf(_GT * (1 - _GR), 13)
    J = ph[:, :, None] * pa[:, None, :]
    i, j = np.meshgrid(np.arange(13), np.arange(13), indexing="ij")
    return np.stack([(J * (i > j)).sum((1, 2)), (J * (i < j)).sum((1, 2)), (J * (i + j > 2)).sum((1, 2))], 1)


GRID = None


def solve_lams(fair):  # fair: (N,3) pH, pA, pOver2.5 -> (N,2) home/away goal rates
    global GRID
    if GRID is None:
        GRID = _grid()
    out = np.zeros((len(fair), 2))
    for s in range(0, len(fair), 300):
        f = fair[s:s + 300]
        d = ((GRID[None, :, :] - f[:, None, :]) ** 2).sum(2)
        k = d.argmin(1)
        out[s:s + 300] = np.stack([_GT[k] * _GR[k], _GT[k] * (1 - _GR[k])], 1)
    return out


# states (a,b,c,d) = 1H home, 1H away, 2H home, 2H away, each 0..7
_K = 8
A_, B_, C_, D_ = [x.ravel() for x in np.meshgrid(*[np.arange(_K)] * 4, indexing="ij")]
FH, FA = A_ + C_, B_ + D_
EVENTS = {
    "DC 1X": FH >= FA, "DC X2": FA >= FH, "DC 12": FH != FA,
    "AH home +1.5": FH - FA >= -1, "AH away +1.5": FA - FH >= -1,
    "home win either half": (A_ > B_) | (C_ > D_), "away win either half": (B_ > A_) | (D_ > C_),
    "both halves Under 1.5": (A_ + B_ <= 1) & (C_ + D_ <= 1), "both halves Over 0.5": (A_ + B_ >= 1) & (C_ + D_ >= 1),
    "home win to nil No": ~((FH > FA) & (FA == 0)), "away win to nil No": ~((FA > FH) & (FH == 0)),
    "home score both halves No": ~((A_ >= 1) & (C_ >= 1)), "away score both halves No": ~((B_ >= 1) & (D_ >= 1)),
    "GG": (FH >= 1) & (FA >= 1), "NG": (FH == 0) | (FA == 0),
}
for L in (0.5, 1.5, 2.5):
    EVENTS[f"2H match Under {L}"] = C_ + D_ < L
    EVENTS[f"2H match Over {L}"] = C_ + D_ > L
    for who, x in (("home", C_), ("away", D_)):
        EVENTS[f"2H {who} Under {L}"] = x < L
        EVENTS[f"2H {who} Over {L}"] = x > L
for lo, hi in ((1, 3), (1, 4), (1, 5), (1, 6), (2, 4), (2, 5), (2, 6), (0, 3), (0, 4)):
    EVENTS[f"multigoals {lo}-{hi}"] = (FH + FA >= lo) & (FH + FA <= hi)
EV_NAMES = list(EVENTS)
EV_MAT = np.stack([EVENTS[k] for k in EV_NAMES], 1).astype(np.float32)  # (4096, E)


# scalar versions (same definitions as EVENTS)
def _ev(a, b, c, d):
    H, A = a + c, b + d
    o = {"DC 1X": H >= A, "DC X2": A >= H, "DC 12": H != A, "AH home +1.5": H - A >= -1, "AH away +1.5": A - H >= -1,
         "home win either half": a > b or c > d, "away win either half": b > a or d > c,
         "both halves Under 1.5": a + b <= 1 and c + d <= 1, "both halves Over 0.5": a + b >= 1 and c + d >= 1,
         "home win to nil No": not (H > A and A == 0), "away win to nil No": not (A > H and H == 0),
         "home score both halves No": not (a >= 1 and c >= 1), "away score both halves No": not (b >= 1 and d >= 1),
         "GG": H >= 1 and A >= 1, "NG": H == 0 or A == 0}
    for L in (0.5, 1.5, 2.5):
        o[f"2H match Under {L}"], o[f"2H match Over {L}"] = c + d < L, c + d > L
        for who, x in (("home", c), ("away", d)):
            o[f"2H {who} Under {L}"], o[f"2H {who} Over {L}"] = x < L, x > L
    for lo, hi in ((1, 3), (1, 4), (1, 5), (1, 6), (2, 4), (2, 5), (2, 6), (0, 3), (0, 4)):
        o[f"multigoals {lo}-{hi}"] = lo <= H + A <= hi
    return [o[k] for k in EV_NAMES]


def goal_events(src, M):
    """M: list of dicts with lg, date, fair(3), hh, ha, fh, fa, [mins_h, mins_a]."""
    M = [m for m in M if m["fair"] is not None]
    fair = np.array([m["fair"] for m in M])
    lam = solve_lams(fair)
    tr = [i for i, m in enumerate(M) if m["date"] < FT_TEST]
    sh = sum(M[i]["hh"] for i in tr) / max(1, sum(M[i]["fh"] for i in tr))
    sa = sum(M[i]["ha"] for i in tr) / max(1, sum(M[i]["fa"] for i in tr))
    print(f"[{src}] {len(M)} matches with prices; 1st-half goal share home {sh:.3f} away {sa:.3f}")
    for s in range(0, len(M), 3000):
        L = lam[s:s + 3000]
        P = [pmf(L[:, 0] * sh, _K), pmf(L[:, 1] * sa, _K), pmf(L[:, 0] * (1 - sh), _K), pmf(L[:, 1] * (1 - sa), _K)]
        J = np.einsum("na,nb,nc,nd->nabcd", *P).reshape(len(L), -1).astype(np.float32)
        PR = J @ EV_MAT
        for j, m in enumerate(M[s:s + 3000]):
            part = "TEST" if m["date"] >= FT_TEST else "train"
            won = _ev(m["hh"], m["ha"], m["fh"] - m["hh"], m["fa"] - m["ha"])
            for e, name in enumerate(EV_NAMES):
                rec(f"football[{src}]", name, float(PR[j, e]), won[e], part, m["lg"])
    # early-goal windows (needs goal minutes)
    TM = [(i, m) for i, m in enumerate(M) if m.get("mins_h") is not None]
    if not TM:
        return
    allm = [x for i, m in TM if m["date"] < FT_TEST for x in m["mins_h"] + m["mins_a"]]
    for t in (10, 15, 20, 30):
        share = sum(x <= t for x in allm) / max(1, len(allm))
        for i, m in TM:
            part = "TEST" if m["date"] >= FT_TEST else "train"
            lh, la = lam[i]
            rec(f"football[{src}]", f"no goal in first {t} min", math.exp(-(lh + la) * share), not any(x <= t for x in m["mins_h"] + m["mins_a"]), part, m["lg"])
            for who, l, mins in (("home", lh, m["mins_h"]), ("away", la, m["mins_a"])):
                rec(f"football[{src}]", f"{who} no goal in first {t} min", math.exp(-l * share), not any(x <= t for x in mins), part, m["lg"])


def fair3(h, d, a):
    try:
        x = [1 / float(v) for v in (h, d, a)]
        if min(float(v) for v in (h, d, a)) <= 1.0:
            return None
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    s = sum(x)
    return [x[0] / s, x[2] / s]


def load_fd():
    out = []
    for f in glob.glob(str(TR / "fdata" / "*.csv")):
        div = Path(f).stem.split("_")[0]
        t = open(f, encoding="latin-1").read().replace("\r\n", "\n").replace("\r", "\n")
        for r in csv.DictReader(io.StringIO(t)):
            try:
                d = dt.datetime.strptime(r["Date"], "%d/%m/%Y" if len(r["Date"]) == 10 else "%d/%m/%y")
                hh, ha, fh, fa = (int(r[k]) for k in ("HTHG", "HTAG", "FTHG", "FTAG"))
                o, u = float(r["Avg>2.5"]), float(r["Avg<2.5"])
            except (KeyError, ValueError, TypeError):
                continue
            f3 = fair3(r.get("AvgH"), r.get("AvgD"), r.get("AvgA"))
            if not f3 or o <= 1 or u <= 1:
                continue
            out.append({"lg": div, "date": d, "fair": f3 + [(1 / o) / (1 / o + 1 / u)], "hh": hh, "ha": ha, "fh": fh, "fa": fa})
    return out


def mins(s):
    return [int(x) for x in re.findall(r"(\d+)(?:'\d+)?", s or "")]


def load_fs():
    rows, seen = [], set()
    for f in sorted((TR / "footystats" / "csv").glob("*.csv")):
        lg = f.name.split("-matches-")[0]
        for r in csv.DictReader(open(f, encoding="utf-8", errors="ignore")):
            if r.get("status") != "complete":
                continue
            try:
                ts = int(r["timestamp"]); k = (ts, r["home_team_name"], r["away_team_name"])
            except (KeyError, ValueError):
                continue
            if k in seen:
                continue
            seen.add(k); rows.append((ts, lg, r))
    rows.sort(key=lambda x: x[0])
    return rows


def fs_goal_matches(rows):
    out = []
    for ts, lg, r in rows:
        try:
            hh, ha, fh, fa = (int(r[k]) for k in ("home_team_goal_count_half_time", "away_team_goal_count_half_time", "home_team_goal_count", "away_team_goal_count"))
            o25 = float(r["odds_ft_over25"])
        except (KeyError, ValueError):
            continue
        f3 = fair3(r.get("odds_ft_home_team_win"), r.get("odds_ft_draw"), r.get("odds_ft_away_team_win"))
        if not f3 or o25 <= 1.0:
            continue
        mh, ma = mins(r.get("home_team_goal_timings")), mins(r.get("away_team_goal_timings"))
        ok = len(mh) == fh and len(ma) == fa
        out.append({"lg": lg, "date": dt.datetime.utcfromtimestamp(ts), "fair": f3 + [min(0.97, (1 / o25) / 1.06)],
                    "hh": hh, "ha": ha, "fh": fh, "fa": fa, "mins_h": mh if ok else None, "mins_a": ma if ok else None})
    return out


# ---------------------------------------------------------------- football: stat form model (FootyStats)
def iv(r, k):
    try:
        v = int(float(r[k]))
        return v if v >= 0 else None
    except (KeyError, ValueError, TypeError):
        return None


def fs_stats(r):
    o = {}
    for st, a, b in (("shots", "home_team_shots", "away_team_shots"), ("sot", "home_team_shots_on_target", "away_team_shots_on_target"),
                     ("corners", "home_team_corner_count", "away_team_corner_count"), ("fouls", "home_team_fouls", "away_team_fouls"),
                     ("cards2H", "home_team_second_half_cards", "away_team_second_half_cards")):
        h, w = iv(r, a), iv(r, b)
        if h is not None and w is not None and not (st in ("shots", "sot", "corners", "fouls") and h + w == 0):
            o[st] = (h, w)
    y = [iv(r, k) for k in ("home_team_yellow_cards", "away_team_yellow_cards", "home_team_red_cards", "away_team_red_cards")]
    if None not in y:
        o["bookpts"] = (10 * y[0] + 25 * y[2], 10 * y[1] + 25 * y[3])
    g = (iv(r, "home_team_goal_count"), iv(r, "away_team_goal_count"))
    if None not in g:
        o["goals"] = g
    return o


STAT_LINES = {"shots": ([7.5, 8.5, 9.5, 10.5, 11.5, 12.5, 13.5, 14.5, 15.5, 16.5, 17.5], [18.5, 20.5, 22.5, 24.5, 26.5, 28.5, 30.5]),
              "cards2H": ([0.5, 1.5, 2.5, 3.5], [0.5, 1.5, 2.5, 3.5, 4.5]),
              "bookpts": ([5.5, 15.5, 25.5, 35.5, 45.5], [25.5, 35.5, 45.5, 55.5, 65.5, 75.5])}


STAT_MODEL, FIT_ONLY = {}, False


def stat_tests(rows):
    hist = collections.defaultdict(lambda: collections.deque(maxlen=10))
    feats = []  # (date, lg, stat, side, x[4], actual_pair)
    for ts, lg, r in rows:
        st = fs_stats(r)
        h, a = r["home_team_name"], r["away_team_name"]
        H, A = hist[(lg, h)], hist[(lg, a)]
        if len(H) >= 5 and len(A) >= 5:
            def avg(R, s, k):
                v = [x[s][k if side == 0 else 1 - k] for x, side in R if s in x]
                return S.mean(v) if len(v) >= 5 else None
            gd = lambda R: S.mean((x["goals"][0] - x["goals"][1]) * (1 if sd == 0 else -1) for x, sd in R if "goals" in x) if any("goals" in x for x, _ in R) else 0
            sg = gd(H) - gd(A)
            for s in ("shots", "sot", "corners", "fouls", "cards2H", "bookpts"):
                if s not in st:
                    continue
                v = [avg(H, s, 0), avg(H, s, 1), avg(A, s, 0), avg(A, s, 1)]
                if None in v:
                    continue
                feats.append((dt.datetime.utcfromtimestamp(ts), lg, s, [1, v[0], v[3], sg], [1, v[2], v[1], -sg], st[s]))
        hist[(lg, h)].append((st, 0)); hist[(lg, a)].append((st, 1))
    Phi = lambda x: 0.5 * (1 + math.erf(x / math.sqrt(2)))
    for s in ("shots", "sot", "corners", "fouls", "cards2H", "bookpts"):
        F = [f for f in feats if f[2] == s]
        tr = [f for f in F if f[0] < FT_TEST]
        if len(tr) < 1000:
            continue
        coef, sd = {}, {}
        for side in (0, 1):
            X = np.array([f[3 + side] for f in tr], float); y = np.array([f[5][side] for f in tr], float)
            b = np.linalg.lstsq(X, y, rcond=None)[0]
            coef[side], sd[side] = b, float(np.std(y - X @ b))
        print(f"  {s}: train n={len(tr)} home b={np.round(coef[0], 3)} sd={sd[0]:.2f}  away sd={sd[1]:.2f}")
        STAT_MODEL[s] = {"home": {"b": coef[0].tolist(), "sd": sd[0]}, "away": {"b": coef[1].tolist(), "sd": sd[1]}}
        if FIT_ONLY:
            continue
        for d, lg, _, xh, xa, act in F:
            part = "TEST" if d >= FT_TEST else "train"
            mh, ma = max(0.05, float(np.dot(coef[0], xh))), max(0.05, float(np.dot(coef[1], xa)))
            if s in STAT_LINES:
                tl, ml = STAT_LINES[s]
                for who, mu, sg_, val, lines in (("team", mh, sd[0], act[0], tl), ("team", ma, sd[1], act[1], tl),
                                                ("match", mh + ma, math.hypot(sd[0], sd[1]), act[0] + act[1], ml)):
                    for L in lines:
                        po = 1 - Phi((L - mu) / sg_)
                        rec("football[fs-stats]", f"{s} {who} Over", po, val > L, part, lg)
                        rec("football[fs-stats]", f"{s} {who} Under", 1 - po, val < L, part, lg)
            if s in ("shots", "sot", "corners", "fouls"):  # "most X" 1X2: P(home more) etc.
                dm, ds = mh - ma, math.hypot(sd[0], sd[1])
                ph, pa = 1 - Phi((0.5 - dm) / ds), Phi((-0.5 - dm) / ds)
                rec("football[fs-stats]", f"most {s} 1X2 home", ph, act[0] > act[1], part, lg)
                rec("football[fs-stats]", f"most {s} 1X2 away", pa, act[1] > act[0], part, lg)
                rec("football[fs-stats]", f"most {s} home or draw", 1 - pa, act[0] >= act[1], part, lg)
                rec("football[fs-stats]", f"most {s} away or draw", 1 - ph, act[1] >= act[0], part, lg)


def football():
    print("== FOOTBALL goal markets, football-data.co.uk")
    goal_events("fd", load_fd())
    rows = load_fs()
    print("== FOOTBALL goal markets + early goals, FootyStats")
    goal_events("fs", fs_goal_matches(rows))
    print("== FOOTBALL stat markets, FootyStats form model")
    stat_tests(rows)


# ---------------------------------------------------------------- tennis
def tennis():
    sys.path.insert(0, str(HERE))
    import tennis_backtest as TB
    M = [m for m in TB.load() if m["done"] and m["sets"] and m["tour"] in ("ATP", "WTA")]
    test_from = TB.TEST_FROM
    print(f"== TENNIS {len(M)} completed tour matches")

    def pset(pm, bo):
        lo, hi = 0.0, 1.0
        for _ in range(40):
            p = (lo + hi) / 2; q = 1 - p
            v = p * p * (3 - 2 * p) if bo == 3 else p ** 3 * (1 + 3 * q + 6 * q * q)
            lo, hi = (p, hi) if v < pm else (lo, p)
        return (lo + hi) / 2

    rows = []
    for m in M:
        a, b = (m["psw"], m["psl"]) if m["psw"] and m["psl"] else (m["avw"], m["avl"])
        if not a or not b:
            continue
        pw = (1 / a) / (1 / a + 1 / b)
        bo = 5 if m["bo"] == 5 else 3
        fav_is_w = pw >= 0.5
        pf = pset(max(pw, 1 - pw), bo)
        s1 = m["sets"][0]
        fav_won_s1 = (s1[0] > s1[1]) == fav_is_w
        sets_w = sum(x > y for x, y in m["sets"]); sets_l = len(m["sets"]) - sets_w
        fav_sets, dog_sets = (sets_w, sets_l) if fav_is_w else (sets_l, sets_w)
        rows.append((m["date"], bo, pf, fav_won_s1, fav_sets, dog_sets, s1[0] + s1[1], m["tour"]))
    # 1st-set games table from train: by pf band (0.05 wide)
    tab = collections.defaultdict(list)
    for d, bo, pf, _, _, _, g1, _ in rows:
        if d < test_from:
            tab[round(pf * 20)].append(g1)
    for d, bo, pf, fws1, fs, ds, g1, tour in rows:
        part = "TEST" if d >= test_from else "train"
        q = 1 - pf
        rec("tennis", "fav wins 1st set", pf, fws1, part, tour)
        rec("tennis", f"dog to win a set (Bo{bo})", 1 - (pf ** 2 if bo == 3 else pf ** 3), ds >= 1, part, tour)
        rec("tennis", f"fav to win a set (Bo{bo})", 1 - (q ** 2 if bo == 3 else q ** 3), fs >= 1, part, tour)
        if bo == 3:
            rec("tennis", "total sets Under 2.5", pf ** 2 + q ** 2, fs + ds == 2, part, tour)
            rec("tennis", "total sets Over 2.5", 2 * pf * q, fs + ds == 3, part, tour)
        T = tab.get(round(pf * 20)) or []
        if len(T) >= 200:
            for L in (7.5, 8.5, 9.5, 10.5, 12.5):
                po = sum(x > L for x in T) / len(T)
                rec("tennis", f"1st set games Over {L}", po, g1 > L, part, tour)
                rec("tennis", f"1st set games Under {L}", 1 - po, g1 < L, part, tour)


# ---------------------------------------------------------------- hockey
def hockey():
    import eu_hockey_backtest as EH
    HM = json.load(open(HERE / "reports" / "hockey_model.json"))
    con = sqlite3.connect(f"file:{(HERE / 'op_backtest.db').as_posix()}?mode=ro", uri=True, timeout=120)
    rows = con.execute("SELECT eid, league_url, ts, home, away, partial FROM matches WHERE sport='hockey' ORDER BY ts").fetchall()
    odds = {e: json.loads(c) for e, c in con.execute(
        "SELECT o.eid, o.close FROM odds o JOIN matches m USING(eid) WHERE m.sport='hockey' AND o.bt=1 AND o.scope=2")}
    test_from = FT_TEST.timestamp()
    G = []
    for eid, lg, ts, h, a, partial in rows:
        q = [(int(x), int(y)) for x, y in re.findall(r"(\d+):(\d+)", partial or "")]
        if len(q) >= 3 and ts:
            G.append((eid, lg, ts, h, a, q[:3]))
    tr = [g for g in G if g[2] < test_from]
    tot = [sum(x + y for x, y in [g[5][k] for g in tr]) for k in range(3)]
    share = [t / sum(tot) for t in tot]
    print(f"== HOCKEY {len(G)} games; period goal share {[round(s, 3) for s in share]}")
    pc = lambda k, mu: sum(math.exp(-mu) * mu ** i / math.factorial(i) for i in range(int(k) + 1))
    hist = collections.defaultdict(lambda: collections.deque(maxlen=10))
    for eid, lg, ts, h, a, per in G:
        hs, as_ = sum(x for x, _ in per), sum(y for _, y in per)
        part = "TEST" if ts >= test_from else "train"
        lgn = (lg or "").strip("/").split("/", 1)[-1]
        H, A = hist[(lg, h)], hist[(lg, a)]
        if len(H) >= 6 and len(A) >= 6:
            f = lambda D, i: S.mean(x[i] for x in D)
            gd = lambda D: f(D, 0) - f(D, 1)
            mus = []
            for T, O, key in ((H, A, "ft/home"), (A, H, "ft/away")):
                b = HM[key]["b"]
                mus.append(max(0.05, b[0] + b[1] * f(T, 0) + b[2] * f(O, 1) + b[3] * (gd(T) - gd(O))))
            for k in range(3):
                mu = (mus[0] + mus[1]) * share[k]; act = per[k][0] + per[k][1]
                for L in (0.5, 1.5, 2.5):
                    pu = pc(math.floor(L), mu)
                    rec("hockey", f"period {k + 1} Under {L}", pu, act < L, part, lgn)
                    rec("hockey", f"period {k + 1} Over {L}", 1 - pu, act > L, part, lgn)
            p0h, p0a = math.exp(-mus[0]), math.exp(-mus[1])
            rec("hockey", "GG", (1 - p0h) * (1 - p0a), hs >= 1 and as_ >= 1, part, lgn)
            rec("hockey", "NG", 1 - (1 - p0h) * (1 - p0a), hs == 0 or as_ == 0, part, lgn)
            ph = [math.exp(-mus[0]) * mus[0] ** i / math.factorial(i) for i in range(15)]
            pa = [math.exp(-mus[1]) * mus[1] ** i / math.factorial(i) for i in range(15)]
            ah_h = sum(ph[i] * pa[j] for i in range(15) for j in range(15) if i - j >= -1)
            ah_a = sum(ph[i] * pa[j] for i in range(15) for j in range(15) if j - i >= -1)
            rec("hockey", "AH home +1.5 (reg)", ah_h, hs - as_ >= -1, part, lgn)
            rec("hockey", "AH away +1.5 (reg)", ah_a, as_ - hs >= -1, part, lgn)
        bk = odds.get(eid) or {}
        P = [v for v in bk.values() if len(v) == 3 and all(v)]
        if len(P) >= 2:
            fair = [S.mean((1 / p[i]) / sum(1 / x for x in p) for p in P) for i in range(3)]
            rec("hockey", "DC 1X (reg, odds)", fair[0] + fair[1], hs >= as_, part, lgn)
            rec("hockey", "DC X2 (reg, odds)", fair[1] + fair[2], as_ >= hs, part, lgn)
        hist[(lg, h)].append((hs, as_)); hist[(lg, a)].append((as_, hs))


# ---------------------------------------------------------------- report
def report():
    old = json.loads(OUT.read_text()) if OUT.exists() else {}
    out = dict(old)
    sports = {k.split(" |")[0].split(" @")[0] for (k, _) in RES}
    out = {k: v for k, v in out.items() if k.split(" |")[0].split(" @")[0] not in sports}
    for (k, b), v in sorted(RES.items()):
        out.setdefault(k, {})[b] = v
    OUT.write_text(json.dumps(out, indent=1))
    lines = ["=== POOLED: model 80%+ -> really won   (PASS = 82%+ overall AND in TEST, n>=200)"]
    for k, B in sorted(out.items()):
        if " @ " in k or k.endswith(" TEST") or k.endswith(" train"):
            continue
        hi = [B[b] for b in B if b >= "0.80"]
        if not hi:
            continue
        w, n = sum(x[0] for x in hi), sum(x[1] for x in hi)
        T = out.get(k + " TEST", {}); th = [T[b] for b in T if b >= "0.80"]
        tw, tn = sum(x[0] for x in th), sum(x[1] for x in th)
        bands = " ".join(f"{b}:{x[0] / x[1]:.0%}/{x[1]}" for b, x in sorted(B.items()) if x[1] >= 100)
        ok = n >= 200 and w / n >= .82 and tn >= 50 and tw / tn >= .82
        lines.append(f"{'PASS' if ok else '    '} {k:55} 80%+: {w / n:5.1%} n={n:6}  TEST {tw / max(tn, 1):5.1%} n={tn:5}   [{bands}]")
    lines.append("\n=== BY LEAGUE (model 80%+, n>=150): cells BELOW 82% (cap these at Tier 2)")
    for k, B in sorted(out.items()):
        if " @ " in k and "0.80+" in B and B["0.80+"][1] >= 150 and B["0.80+"][0] / B["0.80+"][1] < .82:
            w, n = B["0.80+"]
            lines.append(f"  {k:70} n={n:5} {w / n:5.1%}")
    txt = "\n".join(lines)
    (HERE / "reports" / "gaps_backtest_out.txt").write_text(txt, encoding="utf-8")
    print(txt)


if __name__ == "__main__":
    if sys.argv[1:] == ["fit"]:  # save the stat form-model coefficients used live by gap_picks.py
        FIT_ONLY = True
        stat_tests(load_fs())
        (HERE / "reports" / "gaps_model.json").write_text(json.dumps(STAT_MODEL, indent=1))
        sys.exit()
    which = sys.argv[1:] or ["football", "tennis", "hockey"]
    for w in which:
        globals()[w]()
    report()
