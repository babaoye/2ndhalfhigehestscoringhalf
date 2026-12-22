"""Handball + ice hockey score-line model (same method as football stats / basketball points).

Data: Sportradar (the feed SportyBet settles on) - scores by half / period.
  handball : 'ft' = full time, 'h1' = 1st half                       (SportyBet 18/19/20 full time, 68 1st half)
  hockey   : 'ft' = REGULAR TIME (p1+p2+p3), 'p1' = 1st period          (SportyBet 18/19/20 regular time, 446 1st period)
Model per (period, side): goals = b0 + b1*team_for_avg + b2*opp_against_avg + b3*(team_GD_avg - opp_GD_avg), last 10 matches.
  handball -> normal(sd = residual sd); hockey -> Poisson(mu).

  python sports_model.py fit  <handball|hockey>          # replay this season's leagues, fit on early 60%, calibration on the rest
  python sports_model.py scan <handball|hockey> --to DATE [--n 30]
"""
import argparse, collections, datetime as dt, json, math, re, statistics, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from book_favs import http, sporty_all, LAGOS
from fb_stats_picks import sr, Phi

HERE = Path(__file__).parent
SPORT = {"handball": 6, "hockey": 4, "volleyball": 23, "rugby": 12, "amfootball": 16}
PERIODS = {"handball": ("ft", "h1"), "hockey": ("ft", "p1"), "volleyball": ("ft",), "rugby": ("ft", "h1"), "amfootball": ("ft", "h1")}
SKIP = re.compile(r"women|u1\d|u2\d|youth|junior|esports|srl|simulated|reserve|friendly|whl|ohl|qmjhl|mhl|ncaa|pwhl|cup|sevens|svns", re.I)
# SportyBet market -> (period, who)
MK = {"handball": {"18": ("ft", "tot"), "19": ("ft", "home"), "20": ("ft", "away"), "68": ("h1", "tot")},
      "hockey": {"18": ("ft", "tot"), "19": ("ft", "home"), "20": ("ft", "away"), "446": ("p1", "tot")},
      "volleyball": {"238": ("ft", "tot"), "19": ("ft", "home"), "20": ("ft", "away")},
      "rugby": {"18": ("ft", "tot"), "19": ("ft", "home"), "20": ("ft", "away"), "68": ("h1", "tot"), "69": ("h1", "home"), "70": ("h1", "away")},
      "amfootball": {"225": ("ft", "tot"), "227": ("ft", "home"), "228": ("ft", "away"), "68": ("h1", "tot")}}
LINES = {"handball": {("ft", "tot"): [50.5, 54.5, 58.5, 62.5, 66.5], ("ft", "home"): [25.5, 28.5, 31.5, 34.5], ("ft", "away"): [25.5, 28.5, 31.5, 34.5],
                      ("h1", "tot"): [25.5, 28.5, 31.5]},
         "hockey": {("ft", "tot"): [3.5, 4.5, 5.5, 6.5], ("ft", "home"): [1.5, 2.5, 3.5], ("ft", "away"): [0.5, 1.5, 2.5, 3.5], ("p1", "tot"): [0.5, 1.5]},
         "volleyball": {("ft", "tot"): [150.5, 165.5, 180.5, 195.5], ("ft", "home"): [70.5, 80.5, 90.5, 100.5], ("ft", "away"): [70.5, 80.5, 90.5, 100.5]},
         "rugby": {("ft", "tot"): [35.5, 45.5, 55.5, 65.5], ("ft", "home"): [15.5, 22.5, 29.5], ("ft", "away"): [15.5, 22.5, 29.5],
                   ("h1", "tot"): [15.5, 22.5, 29.5], ("h1", "home"): [7.5, 12.5, 17.5], ("h1", "away"): [7.5, 12.5, 17.5]},
         "amfootball": {("ft", "tot"): [37.5, 43.5, 49.5, 55.5], ("ft", "home"): [17.5, 21.5, 25.5, 29.5], ("ft", "away"): [17.5, 21.5, 25.5, 29.5],
                        ("h1", "tot"): [18.5, 22.5, 26.5]}}


def scores(m, sport):
    """{'ft': (h, a), 'h1'/'p1': (h, a)} from a Sportradar match dict, or None."""
    res = m.get("result") or {}
    if res.get("home") is None or m.get("canceled") or m.get("postponed"):
        return None
    P = m.get("periods") or {}
    p1 = P.get("p1") or {}
    out = {}
    if sport == "hockey":
        ps = [P.get(k) for k in ("p1", "p2", "p3")]
        if not all(ps) or any(p.get("home") is None for p in ps):
            return None
        out["ft"] = (sum(p["home"] for p in ps), sum(p["away"] for p in ps))
        out["p1"] = (p1["home"], p1["away"])
    elif sport == "volleyball":  # points summed over all sets played
        sets = [P[k] for k in ("p1", "p2", "p3", "p4", "p5") if P.get(k) and P[k].get("home") is not None]
        if len(sets) < 3:
            return None
        out["ft"] = (sum(x["home"] for x in sets), sum(x["away"] for x in sets))
    elif sport == "amfootball":
        out["ft"] = (res["home"], res["away"])
        q1, q2 = P.get("p1") or {}, P.get("p2") or {}
        if q1.get("home") is not None and q2.get("home") is not None:
            out["h1"] = (q1["home"] + q2["home"], q1["away"] + q2["away"])
    else:
        out["ft"] = (res["home"], res["away"])
        if p1.get("home") is not None:
            out["h1"] = (p1["home"], p1["away"])
    return out


def features(H, A, per):
    """H, A = lists of {'ft': (for, against), per: ...} (team perspective). Returns home/away feature rows or None."""
    def avg(R, k):
        v = [r[per][k] for r in R if per in r]
        return statistics.mean(v) if len(v) >= 5 else None
    hf, ha, af, aa = avg(H, 0), avg(H, 1), avg(A, 0), avg(A, 1)
    if None in (hf, ha, af, aa):
        return None
    gd = lambda R: statistics.mean(r["ft"][0] - r["ft"][1] for r in R)
    sg = gd(H) - gd(A)
    return [hf, aa, sg], [af, ha, -sg]


def p_over(sport, line, mu, sd):
    if sport == "hockey":
        mu = max(mu, 0.05)
        return 1 - sum(math.exp(-mu) * mu ** i / math.factorial(i) for i in range(int(math.floor(line)) + 1))
    return 1 - Phi((line - mu) / sd)


def seasons_for(sport):
    """season ids seen in the recent matches of teams SportyBet lists now (senior leagues only)."""
    ev = [e for e in sporty_all(SPORT[sport], "1") if not SKIP.search(e.get("_tour", ""))]
    uids = {e[k].split(":")[-1] for e in ev for k in ("homeTeamId", "awayTeamId") if e.get(k)}
    c = collections.Counter()
    with ThreadPoolExecutor(8) as ex:
        for d in ex.map(lambda u: sr(f"stats_team_lastx/{u}/10", 6 * 3600), uids):
            for m in ((d or {}).get("data") or {}).get("matches") or []:
                c[m.get("_seasonid")] += 1
    out = []
    for s, n in c.most_common(60):
        if not s or n < 15:
            continue
        meta = sr(f"stats_season_meta/{s}", None)
        name = (((meta or {}).get("data") or {}).get("season") or {}).get("name") or ""
        if not SKIP.search(name):
            out.append((s, name))
    return out


def fit(sport):
    rows = []
    ss = seasons_for(sport)
    print(f"{len(ss)} seasons:", ", ".join(n for _, n in ss))
    for sid, name in ss:
        d = sr(f"stats_season_fixtures2/{sid}/1", 12 * 3600)
        ms = sorted([m for m in ((d or {}).get("data") or {}).get("matches") or [] if scores(m, sport)], key=lambda m: m["time"]["uts"])
        hist = collections.defaultdict(list)
        for i, m in enumerate(ms):
            s = scores(m, sport)
            h, a = m["teams"]["home"]["uid"], m["teams"]["away"]["uid"]
            H, A = hist[h][-10:], hist[a][-10:]
            if len(H) >= 6 and len(A) >= 6:
                for per in PERIODS[sport]:
                    f = features(H, A, per)
                    if f and per in s:
                        rows.append((i / len(ms), per, f, s[per]))
            hist[h].append({k: (v[0], v[1]) for k, v in s.items()})
            hist[a].append({k: (v[1], v[0]) for k, v in s.items()})
    model, rep, cal = {}, [], collections.defaultdict(list)
    for per in PERIODS[sport]:
        D = [r for r in rows if r[1] == per]
        for side, j in (("home", 0), ("away", 1)):
            tr = [r for r in D if r[0] < 0.6]
            X = np.array([[1] + r[2][j] for r in tr]); y = np.array([r[3][j] for r in tr])
            b, *_ = np.linalg.lstsq(X, y, rcond=None)
            model[f"{per}/{side}"] = {"b": [float(x) for x in b], "sd": float(np.std(y - X @ b))}
            rep.append(f"{per}/{side}: n={len(D)} for {b[1]:+.2f} opp-against {b[2]:+.2f} strength {b[3]:+.2f} sd {model[f'{per}/{side}']['sd']:.2f}")
        for r in D:
            if r[0] < 0.6:
                continue
            mh, ma = model[f"{per}/home"], model[f"{per}/away"]
            muh = mh["b"][0] + sum(c * x for c, x in zip(mh["b"][1:], r[2][0]))
            mua = ma["b"][0] + sum(c * x for c, x in zip(ma["b"][1:], r[2][1]))
            for who, mu, sd, act in (("home", muh, mh["sd"], r[3][0]), ("away", mua, ma["sd"], r[3][1]),
                                     ("tot", muh + mua, math.hypot(mh["sd"], ma["sd"]), r[3][0] + r[3][1])):
                for L in LINES[sport].get((per, who), []):
                    p = p_over(sport, L, mu, sd)
                    cal[f"{per}/{who}"].append((p, act > L)); cal[f"{per}/{who}"].append((1 - p, act < L))
    rep.append("\nTEST calibration (later 40% of each season, unseen when fitting):")
    for k, C in sorted(cal.items()):
        parts = []
        for lo, hi in ((0.60, 0.70), (0.70, 0.80), (0.80, 0.90), (0.90, 1.01)):
            S = [w for p, w in C if lo <= p < hi]; P = [p for p, w in C if lo <= p < hi]
            if len(S) >= 30:
                parts.append(f"said {lo:.0%}-{min(hi, 1):.0%}: {sum(S) / len(S):.0%} happened (n={len(S)}, avg said {statistics.mean(P):.0%})")
        rep.append(f"{k:<10} " + " | ".join(parts))
    txt = "\n".join(rep)
    print(txt)
    (HERE / "reports" / f"{sport}_model.txt").write_text(txt, encoding="utf-8")
    (HERE / "reports" / f"{sport}_model.json").write_text(json.dumps(model, indent=1))


def team_rows(uid, sport):
    d = sr(f"stats_team_lastx/{uid}/10", 6 * 3600)
    out = []
    for m in ((d or {}).get("data") or {}).get("matches") or []:
        s = scores(m, sport)
        if s:
            home = m["teams"]["home"].get("uid") == int(uid)
            out.append({k: (v[0], v[1]) if home else (v[1], v[0]) for k, v in s.items()})
    return out


def load_cal(sport):
    """said-vs-happened points from the fit's unseen-match test -> correction per market type."""
    cal = {}
    for line in (HERE / "reports" / f"{sport}_model.txt").read_text(encoding="utf-8").splitlines():
        m = re.match(r"(\S+/\S+)\s+said", line)
        if m:
            cal[m.group(1)] = sorted([(0.5, 0.5)] + [(int(b) / 100, int(a) / 100) for a, b in
                                     re.findall(r"(\d+)% happened \(n=\d+, avg said (\d+)%\)", line)])
    return cal


def scan(sport, to, n):
    from fb_stats_picks import calibrate
    cal = load_cal(sport)
    model = json.loads((HERE / "reports" / f"{sport}_model.json").read_text())
    end = dt.datetime.combine(dt.date.fromisoformat(to), dt.time(23, 59)).timestamp()
    now = time.time() + 30 * 60
    ev = [e for e in sporty_all(SPORT[sport], "1") if now <= e.get("estimateStartTime", 0) / 1000 <= end and not SKIP.search(e.get("_tour", ""))]
    print(f"{len(ev)} SportyBet {sport} games now..{to}")

    def detail(e):
        for i in range(4):
            try:
                d = http(f"https://www.sportybet.com/api/ng/factsCenter/event?eventId={e['eventId']}&productId=3").get("data") or {}
            except Exception:
                d = {}
            if d.get("markets"):
                return e, d
            time.sleep(3 + 2 * i)
        return e, {}

    with ThreadPoolExecutor(6) as ex:
        det = list(ex.map(detail, ev))
    uids = {e[k].split(":")[-1] for e, _ in det for k in ("homeTeamId", "awayTeamId") if e.get(k)}
    with ThreadPoolExecutor(8) as ex:
        hist = dict(zip(uids, ex.map(lambda u: team_rows(u, sport), uids)))
    legs = []
    for e, d in det:
        H, A = hist.get(e["homeTeamId"].split(":")[-1]) or [], hist.get(e["awayTeamId"].split(":")[-1]) or []
        if len(H) < 6 or len(A) < 6:
            continue
        best = None
        for m in d.get("markets") or []:
            mid = str(m.get("id")); spec = m.get("specifier") or ""
            if mid not in MK[sport] or not spec.startswith("total="):
                continue
            line = float(spec[6:].split("|")[0])
            if line != int(line) + 0.5:
                continue
            per, who = MK[sport][mid]
            f = features(H, A, per)
            if not f or f"{per}/home" not in model:
                continue
            mh, ma = model[f"{per}/home"], model[f"{per}/away"]
            muh = mh["b"][0] + sum(c * x for c, x in zip(mh["b"][1:], f[0]))
            mua = ma["b"][0] + sum(c * x for c, x in zip(ma["b"][1:], f[1]))
            mu, sd = {"home": (muh, mh["sd"]), "away": (mua, ma["sd"]), "tot": (muh + mua, math.hypot(mh["sd"], ma["sd"]))}[who]
            pm = calibrate(cal, f"{per}/{who}", p_over(sport, line, mu, sd))
            if pm is None:
                continue
            oc = {o["desc"].split()[0]: o for o in m.get("outcomes") or [] if o.get("odds") and o.get("isActive", 1)}
            if "Over" not in oc or "Under" not in oc:
                continue
            po, pu = float(oc["Over"]["odds"]), float(oc["Under"]["odds"])
            fo = (1 / po) / (1 / po + 1 / pu)
            for side, price, pb, pmod in (("Over", po, fo, pm), ("Under", pu, 1 - fo, 1 - pm)):
                if float(__import__("os").environ.get("MIN_PRICE", 1.20)) <= price <= 1.70 and pmod >= 0.70 and 0.04 <= pmod - pb <= 0.15:  # MIN_PRICE: user may waive the floor
                    c = {"ko": dt.datetime.fromtimestamp(e["estimateStartTime"] / 1000, LAGOS).strftime("%Y-%m-%d %H:%M"), "lg": e["_tour"],
                         "game": f"{e['homeTeamName']} v {e['awayTeamName']}", "market": m.get("desc") or mid, "stat": f"{per}/{who}",
                         "pick": f"{side} {line:g}", "price": price, "book": pb, "model": pmod, "mu": mu,
                         "eventId": e["eventId"], "marketId": mid, "specifier": spec, "outcomeId": oc[side]["id"]}
                    if best is None or pmod - pb > best["model"] - best["book"]:
                        best = c
        if best:
            legs.append(best)
    legs.sort(key=lambda r: -(r["model"] - r["book"]))
    print(f"{len(legs)} games with a qualifying leg\n")
    for i, r in enumerate(sorted(legs[:n], key=lambda r: r["ko"]), 1):
        print(f"{i:2d} {r['ko'][5:]} {r['game'][:42]:<42} {r['lg'][:26]:<26} | {r['market'][:30]:<30} {r['pick']:<10} @{r['price']:.2f} "
              f"| book {r['book']:.0%} model {r['model']:.0%} (avg {r['mu']:.1f})")
    (HERE / "reports" / f"{sport}_picks_{dt.date.today()}.json").write_text(json.dumps(legs, indent=1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["fit", "scan"]); ap.add_argument("sport", choices=list(SPORT))
    ap.add_argument("--to", default=str(dt.date.today() + dt.timedelta(days=1))); ap.add_argument("--n", type=int, default=30)
    a = ap.parse_args()
    fit(a.sport) if a.cmd == "fit" else scan(a.sport, a.to, a.n)


if __name__ == "__main__":
    main()
