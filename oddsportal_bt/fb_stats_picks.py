"""Football stat-line picks (forward test, like the basketball BKPTS tier): corners, shots on target, cards,
goal kicks, throw-ins, fouls, offsides and goals - totals, each team, 1st half.

Data: Sportradar (the feed SportyBet settles on): each team's last 10 finished matches with full match stats.
Model: team line mu = (team's average FOR + opponent's average AGAINST) / 2 ; match total = home mu + away mu.
       P(over L) from a normal with sd = max(spread seen in those matches, sqrt(mu)) (goals: Poisson).
Model v2 (fb_model2.py): averages + team-strength gap, fitted and tested on ~2,300 matches; calibrated on unseen ones.
Leg kept: price 1.20..1.70, corrected model >= 70%, 4..15 pts above SportyBet's de-vigged chance. Best leg per game.

  python fb_stats_picks.py --to 2026-12-07 [--n 20]
"""
import argparse, collections, datetime as dt, json, math, re, statistics, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from book_favs import http, sporty_events, LAGOS

HERE = Path(__file__).parent
CACHE = HERE / "cache_sr"; CACHE.mkdir(exist_ok=True)
SR = "https://stats.fn.sportradar.com/sportybet/en/Europe:Berlin/gismo/"
SKIP = re.compile(r"women|u1\d|u2\d|youth|junior|esoccer|srl|simulated|virtual|reserve|friendly", re.I)

# SportyBet market id -> (stat, period 'ft'|'h1', who 'tot'|'home'|'away')
MK = {
    "166": ("corners", "ft", "tot"), "900300": ("corners", "ft", "home"), "900301": ("corners", "ft", "away"),
    "177": ("corners", "h1", "tot"), "900302": ("corners", "h1", "home"), "900303": ("corners", "h1", "away"),
    "900393": ("sot", "ft", "tot"), "900546": ("sot", "ft", "home"), "900547": ("sot", "ft", "away"),
    "900550": ("sot", "h1", "tot"), "900654": ("sot", "h1", "home"), "900655": ("sot", "h1", "away"),
    "139": ("cards", "ft", "tot"), "900304": ("cards", "ft", "home"), "900305": ("cards", "ft", "away"),
    "152": ("cards", "h1", "tot"), "900306": ("cards", "h1", "home"), "900307": ("cards", "h1", "away"),
    "900622": ("goalkicks", "ft", "tot"), "900623": ("goalkicks", "ft", "home"), "900624": ("goalkicks", "ft", "away"),
    "900661": ("goalkicks", "h1", "tot"),
    "900769": ("throwins", "ft", "tot"), "900778": ("throwins", "ft", "home"), "900779": ("throwins", "ft", "away"),
    "900782": ("throwins", "h1", "tot"),
    "900342": ("fouls", "ft", "tot"), "900544": ("fouls", "ft", "home"), "900545": ("fouls", "ft", "away"),
    "900541": ("fouls", "h1", "tot"),
    "900396": ("offsides", "ft", "tot"), "900568": ("offsides", "ft", "home"), "900569": ("offsides", "ft", "away"),
    "18": ("goals", "ft", "tot"), "19": ("goals", "ft", "home"), "20": ("goals", "ft", "away"),
    "68": ("goals", "h1", "tot"), "69": ("goals", "h1", "home"), "70": ("goals", "h1", "away"),
}
# Sportradar keys: full-match value, per-period "h1/h2" value
SRK = {"corners": ("124", "1634"), "sot": ("125", "shotsonperiod"), "goalkicks": ("121", "goalkicksperiod"),
       "throwins": ("122", "throwinsperiod"), "fouls": ("129", "foulsperiod"), "offsides": ("123", "offsidesperiod")}


def sr(path, ttl):
    f = CACHE / (re.sub(r"\W", "_", path) + ".json")
    if f.exists() and (ttl is None or time.time() - f.stat().st_mtime < ttl):
        return json.loads(f.read_text())
    for i in range(3):
        try:
            d = http(SR + path)["doc"][0]
            if d.get("event") != "exception":
                f.write_text(json.dumps(d))
                return d
        except Exception:
            pass
        time.sleep(2 * (i + 1))
    return None


def match_stats(mid):
    """{stat: {'ft': (home, away), 'h1': (home, away)}} for a finished match, or None."""
    d = sr(f"match_detailsextended/{mid}", None)
    v = ((d or {}).get("data") or {}).get("values") or {}
    out = {}
    for st, (k, kp) in SRK.items():
        if k in v:
            out[st] = {"ft": (v[k]["value"]["home"], v[k]["value"]["away"])}
            pv = (v.get(kp) or {}).get("value")
            if pv:
                try:
                    out[st]["h1"] = tuple(int(str(pv[s]).split("/")[0]) for s in ("home", "away"))
                except Exception:
                    pass
    if "40" in v:
        # SportyBet "bookings" = yellow 1 + red 2; a second-yellow dismissal counts its yellow AND the red (= 3).
        # Sportradar: 40 = yellows (excluding players later sent off for a 2nd yellow), 45 = yellow/red, 50 = straight red.
        # (Verified on Newcastle v Sunderland 2026-12-06: Y=1, YR=1 -> SportyBet settled 4 bookings.)
        z = {"home": 0, "away": 0}
        y, yr, r = v["40"]["value"], (v.get("45") or {}).get("value") or z, (v.get("50") or {}).get("value") or z
        out["cards"] = {"ft": tuple(int(y[s]) + 3 * int(yr[s]) + 2 * int(r[s]) for s in ("home", "away"))}
        pv, pyr, pr = ((v.get(k) or {}).get("value") for k in ("1627", "yellowredcardsperiod", "1628"))
        if pv:
            try:
                h1 = lambda x, s: int(str(x[s]).split("/")[0]) if x else 0
                out["cards"]["h1"] = tuple(h1(pv, s) + 3 * h1(pyr, s) + 2 * h1(pr, s) for s in ("home", "away"))
            except Exception:
                pass
    return out


def team_history(uid):
    """list of {stat: {period: (for, against)}} for the team's last 10 finished matches."""
    d = sr(f"stats_team_lastx/{uid}/10", 6 * 3600)
    rows = []
    for m in ((d or {}).get("data") or {}).get("matches") or []:
        res = m.get("result") or {}
        if res.get("home") is None or m.get("canceled") or m.get("postponed"):
            continue
        home = (m["teams"]["home"].get("uid") == int(uid))
        s = match_stats(m["_id"])
        g = {"ft": (res["home"], res["away"])}
        p1 = ((m.get("periods") or {}).get("p1")) or {}
        if p1.get("home") is not None:
            g["h1"] = (p1["home"], p1["away"])
        s["goals"] = g
        rows.append({st: {p: (v[0], v[1]) if home else (v[1], v[0]) for p, v in pv.items()} for st, pv in s.items()})
    return rows


def Phi(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def p_over(line, mu, sd, poisson):
    if poisson == "fixed_sd":
        return 1 - Phi((line - mu) / sd)
    if poisson:
        k = int(math.floor(line))
        return 1 - sum(math.exp(-mu) * mu ** i / math.factorial(i) for i in range(k + 1))
    return 1 - Phi((line - mu) / max(sd, math.sqrt(max(mu, 0.25))))


M2 = json.loads((HERE / "reports" / "fb_model2.json").read_text()) if (HERE / "reports" / "fb_model2.json").exists() else {}


def model2(H, A, st, per, who):
    """strength-aware model (fb_model2.py): returns (mu, sd) or None."""
    def avg(R, k):
        v = [r[st][per][k] for r in R if st in r and per in r[st]]
        return statistics.mean(v) if len(v) >= 5 else None
    gd = lambda R: statistics.mean(r["goals"]["ft"][0] - r["goals"]["ft"][1] for r in R if "goals" in r)
    hf, ha, af, aa = avg(H, 0), avg(H, 1), avg(A, 0), avg(A, 1)
    mh, ma = M2.get(f"{st}/{per}/home"), M2.get(f"{st}/{per}/away")
    if None in (hf, ha, af, aa) or not mh or not ma:
        return None
    sg = gd(H) - gd(A)
    muh = mh["b"][0] + mh["b"][1] * hf + mh["b"][2] * aa + mh["b"][3] * sg
    mua = ma["b"][0] + ma["b"][1] * af + ma["b"][2] * ha + ma["b"][3] * (-sg)
    if who == "home":
        return max(muh, 0.05), mh["sd"]
    if who == "away":
        return max(mua, 0.05), ma["sd"]
    return max(muh + mua, 0.05), math.sqrt(mh["sd"] ** 2 + ma["sd"] ** 2)


def model(H, A, st, per, who):
    def vals(R, side):  # side 0 = for, 1 = against
        return [r[st][per][side] for r in R if st in r and per in r[st]]
    hf, ha, af, aa = vals(H, 0), vals(H, 1), vals(A, 0), vals(A, 1)
    if min(len(hf), len(af)) < 6:
        return None
    mh = (statistics.mean(hf) + statistics.mean(aa)) / 2
    ma = (statistics.mean(af) + statistics.mean(ha)) / 2
    if who == "home":
        return mh, statistics.pstdev(hf + aa)
    if who == "away":
        return ma, statistics.pstdev(af + ha)
    tot_h = [a + b for a, b in zip(hf, ha)]; tot_a = [a + b for a, b in zip(af, aa)]
    return mh + ma, statistics.pstdev(tot_h + tot_a)


def load_calib():
    """reports/fb_calib.txt: per (stat/period/who) the model's said-vs-happened points -> piecewise-linear correction."""
    cal = {}
    f = HERE / "reports" / "fb_calib.txt"
    if not f.exists():
        return cal
    for line in f.read_text(encoding="utf-8").splitlines():
        key = line.split()[0]
        pts = [(0.5, 0.5)] + [(int(b) / 100, int(a) / 100) for a, b in re.findall(r"(\d+)% happened \(n=\d+, avg said (\d+)%\)", line)]
        cal[key] = sorted(pts)
    return cal


def calibrate(cal, key, p):
    pts = cal.get(key)
    if not pts:
        return None
    flip = p < 0.5
    q = 1 - p if flip else p
    if q >= pts[-1][0]:
        c = pts[-1][1]
    else:
        c = next(y0 + (y1 - y0) * (q - x0) / (x1 - x0) for (x0, y0), (x1, y1) in zip(pts, pts[1:]) if x0 <= q <= x1)
    return 1 - c if flip else c


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--to", default=str(dt.date.today() + dt.timedelta(days=3)))
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--min-price", type=float, default=1.20, help="price floor (user may waive it for a day)")
    ap.add_argument("--min-gap", type=float, default=0.04, help="model minus SportyBet chance, lower bound (user rule allows 0)")
    a = ap.parse_args()
    end = dt.datetime.combine(dt.date.fromisoformat(a.to), dt.time(23, 59)).timestamp()
    now = time.time() + 30 * 60
    evs = [e for e in sporty_events() if now <= e.get("estimateStartTime", 0) / 1000 <= end and not SKIP.search(e.get("_tour", ""))]
    print(f"{len(evs)} SportyBet football games now..{a.to}")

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
        # goals totals (18-20, 68-70) count too: lower leagues (fl_more_backtest.py, 61 leagues) list goals but rarely corners
        det = [x for x in ex.map(detail, evs) if any(str(m.get("id")) in MK for m in x[1].get("markets") or [])]
    print(f"{len(det)} with stat or goals-total markets")

    uids = {e[k].split(":")[-1] for e, _ in det for k in ("homeTeamId", "awayTeamId") if e.get(k)}
    with ThreadPoolExecutor(8) as ex:
        hist = dict(zip(uids, ex.map(team_history, uids)))
    cal = load_calib()
    legs, every = [], []  # every: ALL qualifying legs (several per game) so longshot.py can pick the best-TIER leg of a game
    for e, d in det:
        H, A = hist.get(e["homeTeamId"].split(":")[-1]) or [], hist.get(e["awayTeamId"].split(":")[-1]) or []
        if len(H) < 6 or len(A) < 6:
            continue
        best = None
        for m in d.get("markets") or []:
            mid = str(m.get("id"))
            spec = m.get("specifier") or ""
            if mid not in MK or not spec.startswith("total=") or "|" in spec:
                continue
            line = float(spec[6:])
            if line != int(line) + 0.5:
                continue  # whole-number (Asian) lines can push
            oc = {o["desc"].split()[0]: o for o in m.get("outcomes") or [] if o.get("odds") and o.get("isActive", 1)}
            if "Over" not in oc or "Under" not in oc:
                continue
            st, per, who = MK[mid]
            r = model2(H, A, st, per, who)
            if not r:
                continue
            mu, sd = r
            if st == "fouls":
                continue  # v2 no better than plain averages for fouls on unseen matches
            pm = p_over(line, mu, sd, True if st == "goals" else "fixed_sd")  # v2 is calibrated on unseen matches
            po, pu = float(oc["Over"]["odds"]), float(oc["Under"]["odds"])
            fo = (1 / po) / (1 / po + 1 / pu)
            for side, price, pb, pmod in (("Over", po, fo, pm), ("Under", pu, 1 - fo, 1 - pm)):
                if a.min_price <= price <= 1.70 and pmod >= 0.70 and a.min_gap <= pmod - pb <= 0.15:
                    c = {"ko": dt.datetime.fromtimestamp(e["estimateStartTime"] / 1000, LAGOS).strftime("%Y-%m-%d %H:%M"),
                         "lg": e["_tour"], "game": f"{e['homeTeamName']} v {e['awayTeamName']}", "market": m.get("desc") or mid,
                         "stat": st, "pick": f"{side} {line:g}", "price": price, "book": pb, "model": pmod, "mu": mu,
                         "eventId": e["eventId"], "marketId": mid, "specifier": spec, "outcomeId": oc[side]["id"]}
                    every.append(c)
                    if best is None or pmod - pb > best["model"] - best["book"]:
                        best = c
        if best:
            legs.append(best)
    legs.sort(key=lambda r: -(r["model"] - r["book"]))
    top = sorted(legs[:a.n], key=lambda r: r["ko"])
    print(f"{len(legs)} games with a qualifying leg; by stat: {dict(collections.Counter(r['stat'] for r in legs))}\n")
    for i, r in enumerate(top, 1):
        print(f"{i:2d} {r['ko'][5:]} {r['game'][:42]:<42} {r['lg'][:26]:<26} | {r['market'][:34]:<34} {r['pick']:<10} @{r['price']:.2f} "
              f"| book {r['book']:.0%} model {r['model']:.0%} (avg {r['mu']:.1f})")
    (HERE / "reports" / f"fb_stats_{dt.date.today()}.json").write_text(json.dumps(top, indent=1))
    (HERE / "reports" / f"fb_stats_all_{dt.date.today()}.json").write_text(json.dumps(legs, indent=1))
    (HERE / "reports" / f"fb_stats_every_{dt.date.today()}.json").write_text(json.dumps(every, indent=1))
    print(f"{len(every)} qualifying legs in all (several per game) -> fb_stats_every_{dt.date.today()}.json")


if __name__ == "__main__":
    main()
