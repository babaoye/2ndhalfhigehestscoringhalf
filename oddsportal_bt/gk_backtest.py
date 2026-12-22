"""Goal-kick markets backtest (SportyBet 900622 match O/U, 900623 home O/U, 900624 away O/U, 900661 1st-half O/U).

SportyBet settles football stats on Sportradar, so Sportradar's match_detailsextended is the truth:
  key "121" = "Goal kicks" (full match, per team), key "goalkicksperiod" = "h1/h2" per team.
Sportradar keeps these for about the last 12 months only, so the sample is ~Dec 2025 -> now.

  python gk_backtest.py fetch     download (free, no login) the 22 FootyStats leagues' fixtures + match stats into cache_sr/
  python gk_backtest.py sporty    look at SportyBet's live goal-kick lines, prices and `probability` (no-margin chance)
  python gk_backtest.py           run the backtest -> reports/gk_calib.json (+ printed table)

Model (pre-match, each team's EARLIER league games only, last 10, needs >= 6):
  team goal kicks: mu = b0 + b1 * own GK-taken average + b2 * opponent's GK-conceded average (= goal kicks its opponents took)
                   + b3 * league running average, fitted by least squares on TRAIN only (home and away fitted separately).
  match total = home mu + away mu; 1st half = same with first-half averages.
  Count distribution: negative binomial, dispersion r fitted on TRAIN by maximum likelihood (one r per target).
Split by date: TRAIN = earliest 65% of predicted games, TEST = latest 35%.
"""
import ast, bisect, collections, datetime as dt, glob, json, math, re, statistics as S, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).parent
CACHE = HERE / "cache_sr"
SR = "https://stats.fn.sportradar.com/sportybet/en/Europe:Berlin/gismo/"
MISS = CACHE / "gk_missing_ids.json"  # match ids Sportradar no longer serves (older than its ~12-month window)
CUTOFF = dt.datetime(2025, 12, 1).timestamp()  # nothing earlier is served (checked: EPL 6 Dec 2025 missing, 27 Dec present)

# FS_LG league name (as in longshot.py) -> Sportradar uniquetournament id
UTID = {"England - Championship": 18, "England - Premier League": 17, "Italy - Serie B": 53, "Italy - Serie A": 23,
        "Spain - LaLiga 2": 54, "Spain - LaLiga": 8, "Netherlands - Eredivisie": 37, "Germany - Bundesliga": 35,
        "Germany - 2. Bundesliga": 44, "Turkiye - Super Lig": 52, "Portugal - Liga Portugal": 238,
        "Greece - Super League": 185, "Romania - Superliga": 152, "Switzerland - Super League": 215,
        "Scotland - Premiership": 36, "Japan - J1 League": 196, "Belgium - Pro League": 38,
        "Norway - Eliteserien": 20, "France - Ligue 1": 34, "Czechia - 1. Liga": 172, "Poland - Ekstraklasa": 202,
        "Denmark - Superliga": 39}

# lines to test = the lines SportyBet really offered on 20 Dec 2026 (gk_backtest.py sporty) +- 1:
#   match 13.5-19.5 (main ~16.5), home 6.5-10.5, away 5.5-9.5, 1st half 6.5-8.5. Prices 1.20+ only at the ends of the ladder.
LINES = {"ft_tot": [12.5, 13.5, 14.5, 15.5, 16.5, 17.5, 18.5, 19.5, 20.5],
         "ft_home": [4.5, 5.5, 6.5, 7.5, 8.5, 9.5, 10.5, 11.5],
         "ft_away": [4.5, 5.5, 6.5, 7.5, 8.5, 9.5, 10.5, 11.5],
         "h1_tot": [5.5, 6.5, 7.5, 8.5, 9.5]}
MARKET = {"ft_tot": "900622", "ft_home": "900623", "ft_away": "900624", "h1_tot": "900661"}
BANDS = [(0.70, 0.75), (0.75, 0.80), (0.80, 0.85), (0.85, 0.90), (0.90, 1.01)]


def fs_leagues():
    """read FS_LG from longshot.py without importing it (importing runs it)."""
    src = (HERE / "longshot.py").read_text(encoding="utf-8")
    m = re.search(r"^FS_LG = (\{.*?\})\n", src, re.S | re.M)
    return ast.literal_eval(m.group(1))


def get(path, ttl=None):
    """Sportradar gismo doc, cached in cache_sr/ with the same file names as fb_stats_picks.sr(). One try per call."""
    from book_favs import http
    f = CACHE / (re.sub(r"\W", "_", path) + ".json")
    if f.exists() and (ttl is None or time.time() - f.stat().st_mtime < ttl):
        return json.loads(f.read_text())
    try:
        d = http(SR + path, tries=2)["doc"][0]
    except Exception:
        return None
    if d.get("event") == "exception":
        return {"exception": True}
    f.write_text(json.dumps(d))
    return d


def seasons(utid):
    d = get(f"uniquetournament_seasons/{utid}", 7 * 86400) or {}
    ss = (d.get("data") or {}).get("seasons") or []
    return [s for s in ss if s["end"]["uts"] >= CUTOFF and s["start"]["uts"] <= time.time()]


def fixtures(sid, ttl=12 * 3600):
    d = get(f"stats_season_fixtures2/{sid}/1", ttl) or {}
    return ((d.get("data") or {}).get("matches")) or []


def finished(m):
    return (m.get("result") or {}).get("home") is not None and not m.get("canceled") and not m.get("postponed")


def fetch():
    miss = set(json.loads(MISS.read_text())) if MISS.exists() else set()
    todo = []
    for lg, ut in UTID.items():
        n = 0
        for s in seasons(ut):
            for m in fixtures(s["_id"]):
                if finished(m) and m["time"]["uts"] >= CUTOFF and m["_id"] not in miss:
                    n += 1
                    if not (CACHE / f"match_detailsextended_{m['_id']}.json").exists():
                        todo.append(m["_id"])
        print(f"{lg:28} {n:5} finished since {dt.date.fromtimestamp(CUTOFF)}")
    print(f"{len(todo)} match stat files to download", flush=True)
    done = [0]

    def one(mid):
        d = get(f"match_detailsextended/{mid}")
        done[0] += 1
        if done[0] % 250 == 0:
            print(f"  {done[0]}/{len(todo)}", flush=True)
        return mid, d

    with ThreadPoolExecutor(6) as ex:
        for mid, d in ex.map(one, todo):
            if d and d.get("exception"):
                miss.add(mid)
    MISS.write_text(json.dumps(sorted(miss)))
    print("done; not served:", len(miss))


# ---------------------------------------------------------------- SportyBet live check
def sporty():
    from book_favs import http, sporty_events
    want = {"900622", "900623", "900624", "900661"}
    evs = [e for e in sporty_events() if e.get("estimateStartTime", 0) / 1000 > time.time() + 600]
    FS = fs_leagues()
    evs = [e for e in evs if e.get("_tour") in FS][:60]
    print(f"{len(evs)} upcoming games in the 22 leagues sampled")
    rows, carried = [], collections.Counter()
    for e in evs:
        try:
            d = http(f"https://www.sportybet.com/api/ng/factsCenter/event?eventId={e['eventId']}&productId=3").get("data") or {}
        except Exception:
            continue
        for mk in d.get("markets") or []:
            if str(mk.get("id")) not in want:
                continue
            carried[str(mk["id"])] += 1
            for o in mk.get("outcomes") or []:
                rows.append({"eventId": e["eventId"], "uts": e.get("estimateStartTime", 0) // 1000, "game": f"{d.get('homeTeamName')} v {d.get('awayTeamName')}", "lg": e["_tour"],
                             "mk": str(mk["id"]), "name": mk.get("desc"), "line": mk.get("specifier"),
                             "out": o.get("desc"), "odds": float(o.get("odds") or 0), "prob": o.get("probability"),
                             "active": o.get("isActive")})
    print("games carrying each market:", dict(carried))
    out = HERE / "reports" / "gk_sporty_check.json"
    out.write_text(json.dumps(rows, indent=1))
    for r in rows[:80]:
        print(r)
    print(f"... {len(rows)} outcomes -> {out}")


# ---------------------------------------------------------------- dataset + model
def load_games():
    """[(uts, league, home uid, away uid, ft(h, a), h1(h, a) or None)] for the 22 leagues, date order."""
    FS = fs_leagues()
    assert set(FS) == set(UTID), "FS_LG in longshot.py changed: update UTID"
    games, bad, seen = [], collections.Counter(), set()
    for lg, ut in UTID.items():
        for s in seasons(ut):
            for m in fixtures(s["_id"], None):
                if not finished(m) or m["time"]["uts"] < CUTOFF or m["_id"] in seen:
                    continue
                f = CACHE / f"match_detailsextended_{m['_id']}.json"
                if not f.exists():
                    bad["no file"] += 1
                    continue
                seen.add(m["_id"])
                v = ((json.loads(f.read_text()).get("data") or {}).get("values")) or {}
                if "121" not in v:
                    bad["no goal-kick key"] += 1
                    continue
                assert v["121"]["name"] == "Goal kicks", v["121"]["name"]
                ft = (int(v["121"]["value"]["home"]), int(v["121"]["value"]["away"]))
                h1 = None
                pv = (v.get("goalkicksperiod") or {}).get("value")
                if pv:
                    try:
                        ph = [int(x) for x in str(pv["home"]).split("/")]
                        pa = [int(x) for x in str(pv["away"]).split("/")]
                        if len(ph) == 2 and len(pa) == 2:
                            if ph[0] + ph[1] == ft[0] and pa[0] + pa[1] == ft[1]:
                                h1 = (ph[0], pa[0])
                                bad["h1+h2 == FT"] += 1
                            else:
                                bad["h1+h2 != FT (h1 dropped)"] += 1
                    except Exception:
                        bad["bad period value"] += 1
                else:
                    bad["no period split"] += 1
                if ft == (0, 0):
                    bad["FT 0-0 goal kicks (dropped: stat not collected)"] += 1
                    continue
                games.append((m["time"]["uts"], lg, m["teams"]["home"]["uid"], m["teams"]["away"]["uid"], ft, h1))
    games.sort()
    return games, bad


def nb_cdf(k, mu, r):
    """P(X <= k) for negative binomial with mean mu, size r (r = inf -> Poisson)."""
    if k < 0:
        return 0.0
    if r is None or r > 1e6:
        t = math.exp(-mu); s = t
        for i in range(1, k + 1):
            t *= mu / i; s += t
        return min(s, 1.0)
    p = r / (r + mu)
    t = p ** r; s = t
    for i in range(1, k + 1):
        t *= (i - 1 + r) / i * (1 - p); s += t
    return min(s, 1.0)


def nb_logpmf(k, mu, r):
    if r > 1e6:
        return -mu + k * math.log(mu) - math.lgamma(k + 1)
    return (math.lgamma(k + r) - math.lgamma(r) - math.lgamma(k + 1) + r * math.log(r / (r + mu)) + k * math.log(mu / (r + mu)))


def lstsq(X, y):
    """ordinary least squares via normal equations (small k)."""
    k = len(X[0])
    A = [[sum(x[i] * x[j] for x in X) for j in range(k)] for i in range(k)]
    b = [sum(x[i] * t for x, t in zip(X, y)) for i in range(k)]
    for i in range(k):  # Gauss-Jordan
        p = max(range(i, k), key=lambda r: abs(A[r][i]))
        A[i], A[p], b[i], b[p] = A[p], A[i], b[p], b[i]
        for r in range(k):
            if r != i:
                f = A[r][i] / A[i][i]
                A[r] = [a - f * c for a, c in zip(A[r], A[i])]
                b[r] -= f * b[i]
    return [b[i] / A[i][i] for i in range(k)]


def mean_or_none(R, i):
    v = [x[i] for x in R if x[i] is not None]
    return S.mean(v) if v else None


def feat(H, A, L):
    m = mean_or_none
    return {"hf": m(H, 0), "ha": m(H, 1), "af": m(A, 0), "aa": m(A, 1), "hf1": m(H, 2), "ha1": m(H, 3), "af1": m(A, 2),
            "aa1": m(A, 3), "lg": L[1] / L[0], "lg1": L[3] / L[2] if L[2] >= 40 else None}


def features(games, upcoming=()):
    """for each game where both teams have >= 6 earlier league games: features + actuals. No lookahead.
    upcoming = [(league, home uid, away uid, key)] -> also returns features as of now for those."""
    hist = collections.defaultdict(list)   # uid -> [(ft_for, ft_against, h1_for, h1_against)]
    lgsum = collections.defaultdict(lambda: [0, 0, 0, 0])  # league -> [team-games, gk sum, h1 team-games, h1 sum]
    rows = []
    for uts, lg, h, a, ft, h1 in games:
        H, A = hist[h][-10:], hist[a][-10:]
        L = lgsum[lg]
        if len(H) >= 6 and len(A) >= 6 and L[0] >= 40:
            rows.append({"uts": uts, "league": lg, "f": feat(H, A, L), "ft": ft, "h1": h1})
        hist[h].append((ft[0], ft[1], h1[0] if h1 else None, h1[1] if h1 else None))
        hist[a].append((ft[1], ft[0], h1[1] if h1 else None, h1[0] if h1 else None))
        L[0] += 2; L[1] += ft[0] + ft[1]
        if h1:
            L[2] += 2; L[3] += h1[0] + h1[1]
    now = {}
    for lg, h, a, key in upcoming:
        H, A = hist[h][-10:], hist[a][-10:]
        if len(H) >= 6 and len(A) >= 6 and lgsum[lg][0] >= 40:
            now[key] = feat(H, A, lgsum[lg])
    return rows, now


def xrow(f, side, half):
    s = "1" if half else ""
    if None in (f["hf" + s], f["aa" + s], f["af" + s], f["ha" + s], f["lg" + s]):
        return None
    if side == "home":
        return [1.0, f["hf" + s], f["aa" + s], f["lg" + s]]
    return [1.0, f["af" + s], f["ha" + s], f["lg" + s]]


def fit_r(pairs):
    """ML dispersion for NB over a grid; pairs = [(mu, k)]."""
    best = None
    for r in [2, 3, 4, 5, 6, 8, 10, 12, 15, 20, 25, 30, 40, 60, 100, 200, 1e7]:
        ll = sum(nb_logpmf(k, max(mu, 0.1), r) for mu, k in pairs)
        if best is None or ll > best[1]:
            best = (r, ll)
    return best[0]


def run():
    games, bad = load_games()
    print(f"{len(games)} league games with goal kicks, {dt.date.fromtimestamp(games[0][0])} .. {dt.date.fromtimestamp(games[-1][0])}")
    print("data checks:", dict(bad))
    # upcoming games from the SportyBet check (SportyBet eventId sr:match:N = Sportradar match id N)
    chk = json.loads((HERE / "reports" / "gk_sporty_check.json").read_text()) if (HERE / "reports" / "gk_sporty_check.json").exists() else []
    teams = {}
    for lg, ut in UTID.items():
        for s_ in seasons(ut):
            for m in fixtures(s_["_id"], None):
                teams[m["_id"]] = (lg, m["teams"]["home"]["uid"], m["teams"]["away"]["uid"])
    ups = {int(str(r["eventId"]).split(":")[-1]) for r in chk if "eventId" in r}
    rows, now = features(games, [teams[i] + (i,) for i in ups if i in teams])
    cut_i = int(len(rows) * 0.65)
    cut = rows[cut_i]["uts"]
    for i, r in enumerate(rows):
        r["test"] = r["uts"] >= cut
    train = [r for r in rows if not r["test"]]
    print(f"{len(rows)} predicted games: TRAIN {len(train)} (to {dt.date.fromtimestamp(cut)}), TEST {len(rows) - len(train)}")

    # fit mean models on TRAIN
    coef = {}
    for half in (False, True):
        for side, idx in (("home", 0), ("away", 1)):
            X, y = [], []
            for r in train:
                act = r["h1"] if half else r["ft"]
                x = xrow(r["f"], side, half)
                if x and act:
                    X.append(x); y.append(act[idx])
            coef[(half, side)] = lstsq(X, y)
    def mus(r, half):
        xh, xa = xrow(r["f"], "home", half), xrow(r["f"], "away", half)
        if not xh or not xa:
            return None
        bh, ba = coef[(half, "home")], coef[(half, "away")]
        return max(sum(b * x for b, x in zip(bh, xh)), 0.3), max(sum(b * x for b, x in zip(ba, xa)), 0.3)
    preds = []  # (row, target, mu, actual)
    for r in rows:
        m = mus(r, False)
        if m:
            preds += [(r, "ft_home", m[0], r["ft"][0]), (r, "ft_away", m[1], r["ft"][1]), (r, "ft_tot", m[0] + m[1], sum(r["ft"]))]
        if r["h1"]:
            m1 = mus(r, True)
            if m1:
                preds.append((r, "h1_tot", m1[0] + m1[1], sum(r["h1"])))
    disp = {t: fit_r([(mu, k) for r, tt, mu, k in preds if tt == t and not r["test"]]) for t in LINES}
    print("coefficients [const, own avg, opp conceded avg, league avg]:")
    for k, v in coef.items():
        print(f"  {'1H' if k[0] else 'FT'} {k[1]:5}", [round(x, 3) for x in v])
    print("NB dispersion r (TRAIN ML):", disp)
    for t in LINES:
        a = [k for r, tt, mu, k in preds if tt == t]
        m = [mu for r, tt, mu, k in preds if tt == t]
        print(f"  {t}: actual mean {S.mean(a):.2f} var {S.pvariance(a):.2f}; model mean {S.mean(m):.2f} (sd of model means {S.pstdev(m):.2f})")

    # calibration records
    rec = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0, 0, 0]))  # key -> band -> [w, n, tw, tn]
    lgrec = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0]))     # key -> league -> [w, n] at p>=0.80
    linecount = collections.Counter()
    for r, t, mu, k in preds:
        for L in LINES[t]:
            pu = nb_cdf(int(math.floor(L)), mu, disp[t])
            for side, p, won in (("Over", 1 - pu, k > L), ("Under", pu, k < L)):
                if p < 0.70:
                    continue
                band = next(f"{lo:.2f}" if lo < 0.9 else "0.90+" for lo, hi in BANDS if lo <= p < hi)
                for key in (f"{t} {side} {L}", f"{t} {side} ALL"):
                    c = rec[key][band]
                    c[0] += won; c[1] += 1
                    if r["test"]:
                        c[2] += won; c[3] += 1
                    if p >= 0.80:
                        g = lgrec[key][r["league"]]
                        g[0] += won; g[1] += 1
    # verdicts
    out = {"generated": dt.datetime.now().isoformat(timespec="seconds"), "games": len(games), "predicted": len(rows),
           "train_to": str(dt.date.fromtimestamp(cut)), "data_checks": dict(bad), "dispersion": disp,
           "coef": {f"{'h1' if k[0] else 'ft'}/{k[1]}": v for k, v in coef.items()}, "markets": MARKET, "cells": {}}
    print(f"\n{'key':24} " + "  ".join(f"{b[0]:.2f}+".rjust(17) for b in BANDS) + "   verdict")
    for key in sorted(rec, key=lambda s: (s.split()[0], s.split()[1], 99 if s.endswith("ALL") else float(s.split()[2]))):
        B = rec[key]
        cells = {b: {"w": v[0], "n": v[1], "rate": round(v[0] / v[1], 4) if v[1] else None,
                     "test_w": v[2], "test_n": v[3], "test_rate": round(v[2] / v[3], 4) if v[3] else None} for b, v in B.items()}
        verdict = {}
        for tier, bar in (("T1", 0.82), ("T2", 0.78)):
            thr = None
            for lo in ("0.70", "0.75", "0.80", "0.85", "0.90+"):
                up = [b for b in ("0.70", "0.75", "0.80", "0.85", "0.90+") if b >= lo]
                have = [b for b in up if b in B]
                if not have or any(B[b][1] < 200 or B[b][0] / B[b][1] < bar for b in have):
                    continue
                tw, tn = sum(B[b][2] for b in have), sum(B[b][3] for b in have)
                if tn >= 100 and tw / tn >= bar:
                    thr = {"from": lo, "n": sum(B[b][1] for b in have), "rate": round(sum(B[b][0] for b in have) / sum(B[b][1] for b in have), 4),
                           "test_n": tn, "test_rate": round(tw / tn, 4)}
                    break
            verdict[tier] = thr
        weak = {lg: [w, n] for lg, (w, n) in lgrec[key].items() if n >= 30 and w / n < 0.80}
        out["cells"][key] = {"bands": cells, "verdict": verdict, "league_80plus": {lg: v for lg, v in lgrec[key].items()}, "weak_leagues": weak}
        line = "  ".join((f"{v[0] / v[1]:5.1%} {v[1]:4} T{(v[2] / v[3] if v[3] else 0):4.0%}" if v[1] else " " * 17).rjust(17)
                         for v in (B.get(f"{lo:.2f}" if lo < 0.9 else "0.90+", [0, 0, 0, 0]) for lo, hi in BANDS))
        vd = "T1 from " + verdict["T1"]["from"] if verdict["T1"] else ("T2 from " + verdict["T2"]["from"] if verdict["T2"] else "-")
        print(f"{key:24} {line}   {vd}")
    # model vs SportyBet's own no-margin chance on the live games checked (tiny sample: illustration only)
    live = []
    for r in chk:
        mid = int(str(r.get("eventId", "0")).split(":")[-1])
        f = now.get(mid)
        if not f or not r.get("prob"):
            continue
        t = {"900622": "ft_tot", "900623": "ft_home", "900624": "ft_away", "900661": "h1_tot"}[r["mk"]]
        half = t == "h1_tot"
        m = mus({"f": f}, half)
        if not m:
            continue
        mu = m[0] if t == "ft_home" else m[1] if t == "ft_away" else m[0] + m[1]
        L = float(r["line"].split("=")[1])
        pu = nb_cdf(int(math.floor(L)), mu, disp[t])
        p = pu if r["out"].startswith("Under") else 1 - pu
        live.append({"game": r["game"], "market": t, "pick": r["out"], "odds": r["odds"], "sporty_prob": round(float(r["prob"]), 3),
                     "model": round(p, 3), "mu": round(mu, 2)})
    out["live_vs_sporty"] = live
    if live:
        print("\nlive games: model vs SportyBet no-margin chance (only legs priced 1.20+ where model >= 0.70)")
        for x in live:
            if x["odds"] >= 1.20 and x["model"] >= 0.70:
                print(f"  {x['game'][:34]:34} {x['market']:8} {x['pick']:11} {x['odds']:5} sporty {x['sporty_prob']:.3f} model {x['model']:.3f}")
        d = [x["model"] - x["sporty_prob"] for x in live]
        print(f"  all {len(live)} outcomes: mean |model - sporty| = {S.mean(abs(v) for v in d):.3f}")
    (HERE / "reports" / "gk_calib.json").write_text(json.dumps(out, indent=1))
    print("\n-> reports/gk_calib.json")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "run"
    {"fetch": fetch, "sporty": sporty, "run": run}[cmd]()
