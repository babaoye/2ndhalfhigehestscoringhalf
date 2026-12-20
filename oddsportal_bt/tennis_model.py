"""Tennis total-games model (singles, best of 3) vs SportyBet 'Total games' (189) and player total games (190/191).

Data: Sportradar stats_team_lastx/{player}/50 for every player on SportyBet now + all their opponents.
For each past match, features use ONLY each player's matches before that date (last <=15 valid, need >=6):
   avg games won, avg games lost, avg total games, game-difference strength.
Fit linear models on the EARLIER 60% of dates; predictive distribution = model mean + real training residuals
(empirical, so the 2-set/3-set bimodality is kept). Calibration measured on the LATER 40% (unseen), and the
correction from that test is applied in the scan.

  python tennis_model.py fit
  python tennis_model.py scan [--to DATE] [--n N]
"""
import argparse, bisect, collections, datetime as dt, json, re, statistics, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from book_favs import sporty_all, http
from fb_stats_picks import sr

HERE = Path(__file__).parent
LAGOS = dt.timezone(dt.timedelta(hours=1))
LINES = {"tot": [18.5, 19.5, 20.5, 21.5, 22.5, 23.5, 24.5], "home": [8.5, 9.5, 10.5, 11.5, 12.5, 13.5], "away": [8.5, 9.5, 10.5, 11.5, 12.5, 13.5]}
MK = {"189": "tot", "190": "home", "191": "away"}


def valid(m):
    p = m.get("periods") or {}
    return (m.get("bestof") == 3 and not m.get("walkover") and not m.get("retired") and not m.get("canceled")
            and (m.get("result") or {}).get("winner") and "p1" in p and "p2" in p
            and "/" not in m["teams"]["home"]["name"] + m["teams"]["away"]["name"])


def games(m):
    p = m["periods"]
    return sum(p[k]["home"] for k in ("p1", "p2", "p3") if k in p), sum(p[k]["away"] for k in ("p1", "p2", "p3") if k in p)


def player_rows(uid):
    """uid -> list of (uts, match_id, games_for, games_against) sorted by time."""
    d = sr(f"stats_team_lastx/{uid}/50", 6 * 3600)
    out = []
    for m in ((d or {}).get("data") or {}).get("matches") or []:
        if not valid(m):
            continue
        h, a = games(m)
        home = str(m["teams"]["home"]["uid"]) == str(uid)
        opp = m["teams"]["away" if home else "home"]["uid"]
        out.append((m["time"]["uts"], m["_id"], h if home else a, a if home else h, str(opp)))
    return sorted(out)


def feats(R, before):
    R = [r for r in R if r[0] < before][-15:]
    if len(R) < 6:
        return None
    gw = statistics.mean(r[2] for r in R); gl = statistics.mean(r[3] for r in R)
    return gw, gl, gw + gl, gw - gl


def X_for(fa, fb):
    """features for (player A games, player B games, total)."""
    return {"home": [1, fa[0], fb[1], fa[3] - fb[3]],
            "away": [1, fb[0], fa[1], fb[3] - fa[3]],
            "tot": [1, fa[2], fb[2], abs(fa[3] - fb[3])]}


def p_over(mu, res, L):
    # fraction of residuals with mu + r > L  -> r > L - mu
    return 1 - bisect.bisect_right(res, L - mu) / len(res)


def collect(uids):
    hist = {}
    with ThreadPoolExecutor(8) as ex:
        hist.update(zip(uids, ex.map(player_rows, uids)))
    opps = {r[4] for R in hist.values() for r in R} - set(hist)
    opps = list(opps)[:3000]
    print(f"{len(hist)} SportyBet players, fetching {len(opps)} opponents", flush=True)
    with ThreadPoolExecutor(8) as ex:
        hist.update(zip(opps, ex.map(player_rows, opps)))
    return hist


def fit():
    ev = sporty_all(5, "186")
    uids = {e[k].split(":")[-1] for e in ev for k in ("homeTeamId", "awayTeamId") if e.get(k)}
    hist = collect(uids)
    rows, seen = [], set()
    for uid, R in hist.items():
        for uts, mid, gf, ga, opp in R:
            if mid in seen or opp not in hist:
                continue
            seen.add(mid)
            fa, fb = feats(R, uts), feats(hist[opp], uts)
            if fa and fb:
                rows.append((uts, X_for(fa, fb), {"home": gf, "away": ga, "tot": gf + ga}))
    rows.sort(key=lambda r: r[0])
    cut = rows[int(len(rows) * 0.6)][0]
    tr = [r for r in rows if r[0] < cut]; te = [r for r in rows if r[0] >= cut]
    print(f"{len(rows)} matches with both players' history ({len(tr)} train / {len(te)} test)")
    model, rep = {}, []
    for k in ("home", "away", "tot"):
        X = np.array([r[1][k] for r in tr]); y = np.array([r[2][k] for r in tr])
        b, *_ = np.linalg.lstsq(X, y, rcond=None)
        res = sorted(float(v) for v in y - X @ b)
        Xt = np.array([r[1][k] for r in te]); yt = np.array([r[2][k] for r in te])
        mae = float(np.mean(np.abs(yt - Xt @ b))); mae0 = float(np.mean(np.abs(yt - np.mean(y))))
        model[k] = {"b": [float(v) for v in b], "res": res}
        rep.append(f"{k:<5} coef {np.round(b, 2).tolist()}  TEST error: league-average guess {mae0:.2f} -> model {mae:.2f} ({(mae0 - mae) / mae0:+.0%})")
    cal, txt = {}, []
    for k in ("home", "away", "tot"):
        m = model[k]; C = []
        for r in te:
            mu = sum(c * x for c, x in zip(m["b"], r[1][k]))
            for L in LINES[k]:
                p = p_over(mu, m["res"], L)
                C += [(p, r[2][k] > L), (1 - p, r[2][k] < L)]
        parts, pts = [], [(0.5, 0.5)]
        for lo, hi in ((0.55, 0.60), (0.60, 0.65), (0.65, 0.70), (0.70, 0.75), (0.75, 0.80), (0.80, 0.85), (0.85, 0.90), (0.90, 1.01)):
            S = [w for p, w in C if lo <= p < hi]; P = [p for p, w in C if lo <= p < hi]
            if len(S) >= 40:
                parts.append(f"said {statistics.mean(P):.0%}: {sum(S) / len(S):.0%} (n={len(S)})")
                pts.append((statistics.mean(P), max(pts[-1][1], sum(S) / len(S))))
        cal[k] = pts
        txt.append(f"{k:<5} " + " | ".join(parts))
    out = "\n".join(rep + ["", "TEST calibration (later 40% of dates, unseen):"] + txt)
    print(out)
    (HERE / "reports" / "tennis_model.txt").write_text(out, encoding="utf-8")
    model["cal"] = cal
    (HERE / "reports" / "tennis_model.json").write_text(json.dumps(model))


def scan(to, n):
    from fb_stats_picks import calibrate
    model = json.loads((HERE / "reports" / "tennis_model.json").read_text())
    end = dt.datetime.combine(dt.date.fromisoformat(to), dt.time(23, 59)).timestamp()
    now = time.time() + 30 * 60
    ev = [e for e in sporty_all(5, "186") if now <= e.get("estimateStartTime", 0) / 1000 <= end
          and "/" not in e.get("homeTeamName", "") + e.get("awayTeamName", "")]
    print(f"{len(ev)} SportyBet singles tennis games now..{to}")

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
    uids = {e[k].split(":")[-1] for e, _ in det for k in ("homeTeamId", "awayTeamId")}
    with ThreadPoolExecutor(8) as ex:
        hist = dict(zip(uids, ex.map(player_rows, uids)))
    legs = []
    for e, d in det:
        fa = feats(hist.get(e["homeTeamId"].split(":")[-1]) or [], 1e12)
        fb = feats(hist.get(e["awayTeamId"].split(":")[-1]) or [], 1e12)
        if not (fa and fb):
            continue
        X = X_for(fa, fb); best = None
        for m in d.get("markets") or []:
            mid = str(m.get("id")); spec = m.get("specifier") or ""
            if mid not in MK or "total=" not in spec:
                continue
            k = MK[mid]
            line = float(re.search(r"total=([\d.]+)", spec).group(1))
            mu = sum(c * x for c, x in zip(model[k]["b"], X[k]))
            praw = p_over(mu, model[k]["res"], line)
            pm = calibrate(model["cal"], k, praw)
            oc = {o["desc"].split()[0]: o for o in m.get("outcomes") or [] if o.get("odds") and o.get("isActive", 1)}
            if "Over" not in oc or "Under" not in oc or pm is None:
                continue
            po, pu = float(oc["Over"]["odds"]), float(oc["Under"]["odds"])
            fo = (1 / po) / (1 / po + 1 / pu)
            for side, price, pb, pmod, raw in (("Over", po, fo, pm, praw), ("Under", pu, 1 - fo, 1 - pm, 1 - praw)):
                if 1.20 <= price <= 1.70 and pmod >= 0.70 and 0.04 <= pmod - pb <= 0.15:
                    c = {"ko": dt.datetime.fromtimestamp(e["estimateStartTime"] / 1000, LAGOS).strftime("%Y-%m-%d %H:%M"),
                         "lg": e.get("sport", {}).get("category", {}).get("tournament", {}).get("name", ""),
                         "game": f"{e['homeTeamName']} v {e['awayTeamName']}", "market": m.get("desc") or mid, "stat": k,
                         "pick": f"{side} {line:g}", "price": price, "book": pb, "model": pmod, "raw": raw, "mu": mu,
                         "eventId": e["eventId"], "marketId": mid, "specifier": spec, "outcomeId": oc[side]["id"]}
                    if best is None or pmod - pb > best["model"] - best["book"]:
                        best = c
        if best:
            legs.append(best)
    legs.sort(key=lambda r: -(r["model"] - r["book"]))
    print(f"{len(legs)} games with a qualifying leg\n")
    for i, r in enumerate(legs[:n], 1):
        print(f"{i:2d} {r['ko'][5:]} {r['game'][:40]:<40} {r['lg'][:26]:<26} | {r['market'][:28]:<28} {r['pick']:<11} @{r['price']:.2f} | book {r['book']:.0%} model {r['model']:.0%} (exp {r['mu']:.1f})")
    (HERE / "reports" / f"tennis_picks_{dt.date.today()}.json").write_text(json.dumps(legs, indent=1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd"); ap.add_argument("--to", default=str(dt.date.today() + dt.timedelta(days=2))); ap.add_argument("--n", type=int, default=40)
    a = ap.parse_args()
    fit() if a.cmd == "fit" else scan(a.to, a.n)
