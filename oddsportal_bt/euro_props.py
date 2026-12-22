"""Euroleague player milestones (points / rebounds / assists "X+") - collect, backtest, live picks.

Data: official Euroleague live API (free, no login) live.euroleague.net/api/Boxscore?gamecode=N&seasoncode=E{YYYY}
-> ../tracking/euroleague/E{YYYY}_{N}.json
Projection = player's average over his last 10 games played (minutes > 0), all seasons in order. Milestone r = k / avg.
TRAIN = seasons E2022-E2024, TEST = E2025-E2026. Calibration -> reports/euro_props_calib.json.
Live: SportyBet markets 768 / 772 / 770 on Euroleague games; est = min(TRAIN, TEST) of the bin (n >= 200 each).

    python euro_props.py collect E2022 E2026
    python euro_props.py bt
    python euro_props.py picks [--tier 1|2|0] [--min-value 1.02] [--book]
"""
import argparse, datetime as dt, glob, json, re, sys, time, urllib.request
from collections import defaultdict, deque
from pathlib import Path

DIR = Path(__file__).parent.parent / "tracking" / "euroleague"
HERE = Path(__file__).parent
ST = {"points": "Points", "rebounds": "TotalRebounds", "assists": "Assistances", "threes": "FieldGoalsMade3"}


def get(u):
    for i in range(4):
        try:
            return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=40).read())
        except Exception:
            time.sleep(2 + 3 * i)
    return None


def collect(s0, s1):
    DIR.mkdir(parents=True, exist_ok=True)
    for y in range(int(s0[1:]), int(s1[1:]) + 1):
        miss, n, g = 0, 0, 0
        while miss < 15 and g < 450:
            g += 1
            f = DIR / f"E{y}_{g}.json"
            if f.exists():
                miss = 0; continue
            d = get(f"https://live.euroleague.net/api/Boxscore?gamecode={g}&seasoncode=E{y}")
            time.sleep(0.3)
            if not d or not d.get("Stats") or d.get("Live"):
                miss += 1; continue
            miss = 0; n += 1
            f.write_text(json.dumps(d), encoding="utf-8")
        print(f"E{y}: {n} new games", flush=True)


def mins(s):
    try:
        a, b = str(s).split(":")
        return int(a) + int(b) / 60
    except ValueError:
        return 0.0


def norm(name):
    return re.sub(r"[^a-z]", "", (name or "").lower())


def games():
    out = []
    for f in glob.glob(str(DIR / "E*_*.json")):
        y, g = Path(f).stem[1:].split("_")
        out.append((int(y), int(g), f))
    for y, g, f in sorted(out):
        yield y, json.load(open(f, encoding="utf-8"))


def size(stat, p):
    if stat == "points":
        return "pts<8" if p < 8 else "pts8-14" if p < 14 else "pts14+"
    if stat == "threes":
        return "3pt<1.5" if p < 1.5 else "3pt1.5-2.5" if p < 2.5 else "3pt2.5+"
    return "lo<3" if p < 3 else "mid3-5" if p < 5 else "hi5+"


def history():
    """player -> deque of last 10 games {stat: value}"""
    H = defaultdict(lambda: deque(maxlen=10))
    for y, d in games():
        for t in d["Stats"]:
            for p in t["PlayersStats"]:
                if mins(p.get("Minutes")) > 0:
                    H[norm(p["Player"])].append({k: p.get(v) or 0 for k, v in ST.items()})
    return H


def bt():
    H = defaultdict(lambda: deque(maxlen=10))
    R = defaultdict(lambda: [0, 0, 0, 0])
    for y, d in games():
        test = y >= 2025
        for t in d["Stats"]:
            for p in t["PlayersStats"]:
                if mins(p.get("Minutes")) <= 0:
                    continue  # did not play -> SportyBet voids
                h = H[norm(p["Player"])]
                if len(h) >= 5:
                    for st, col in ST.items():
                        avg = sum(x[st] for x in h) / len(h)
                        real = p.get(col) or 0
                        if avg < (0.5 if st == "threes" else 1):
                            continue
                        for k in range(1, int(avg * 1.3) + 1):
                            r = k / avg
                            if r < 0.30:
                                continue
                            b = round(0.05 * int(r / 0.05), 2)
                            x = R[(st, size(st, avg), b)]
                            x[2 if test else 0] += 1
                            x[3 if test else 1] += real >= k
                h.append({k: p.get(v) or 0 for k, v in ST.items()})
    out, lines = {}, []
    for st in ST:
        for sz in sorted({k[1] for k in R if k[0] == st}):
            lines.append(f"\n== {st} {sz} (milestone / last-10 average -> real hit rate)")
            for b in sorted({k[2] for k in R if k[:2] == (st, sz)}):
                x = R[(st, sz, b)]
                if x[0] + x[2] < 100:
                    continue
                tr = x[1] / x[0] if x[0] else None
                te = x[3] / x[2] if x[2] else None
                lines.append(f"  r {b:.2f}: TRAIN {'-' if tr is None else f'{tr:.1%}'} (n={x[0]})  TEST {'-' if te is None else f'{te:.1%}'} (n={x[2]})")
                out[f"{st}|{sz}|{b:.2f}"] = {"n_train": x[0], "train": tr, "n_test": x[2], "test": te}
    txt = "\n".join(lines)
    print(txt)
    (HERE / "reports" / "euro_props_bt_out.txt").write_text(txt, encoding="utf-8")
    json.dump(out, open(HERE / "reports" / "euro_props_calib.json", "w"), indent=1)


def team_bt():
    """Assists / Rebounds 1X2 (incl. OT): d = home last-10 avg - away last-10 avg (team totals); real home/draw/away."""
    H = defaultdict(lambda: deque(maxlen=10))
    R = defaultdict(lambda: [0, 0, 0, 0])
    for y, d in games():
        test = y >= 2025
        tt = [t.get("totr") or {} for t in d["Stats"]]
        names = [t["Team"] for t in d["Stats"]]
        if len(tt) != 2:
            continue
        for st, col in (("assists", "Assistances"), ("rebounds", "TotalRebounds")):
            hh, ha = H[(names[0], st)], H[(names[1], st)]
            if len(hh) >= 5 and len(ha) >= 5:
                diff = sum(hh) / len(hh) - sum(ha) / len(ha)
                a, b = tt[0].get(col) or 0, tt[1].get(col) or 0
                for side, sd, won in (("home", diff, a > b), ("away", -diff, b > a)):
                    bb = f"{max(-10, min(10, int(sd // 2) * 2))}"
                    x = R[(st, side, bb)]; x[2 if test else 0] += 1; x[3 if test else 1] += won
        for i, nm in enumerate(names):
            for st, col in (("assists", "Assistances"), ("rebounds", "TotalRebounds")):
                H[(nm, st)].append(tt[i].get(col) or 0)
    out = {}
    for k in sorted(R, key=lambda k: (k[0], k[1], int(k[2]))):
        x = R[k]
        if x[0] >= 50 and x[2] >= 30:
            tr, te = x[1] / x[0], x[3] / x[2]
            out["|".join(k)] = {"n_train": x[0], "train": tr, "n_test": x[2], "test": te}
            print(f"  {k[0]:8} {k[1]:4} diff {k[2]:>3}..: TRAIN {tr:.1%} ({x[0]})  TEST {te:.1%} ({x[2]})")
    json.dump(out, open(HERE / "reports" / "euro_team_calib.json", "w"), indent=1)


def picks(a):
    from book_favs import sporty_all, http, LAGOS
    from book_batch import book, price_now
    CAL = json.load(open(HERE / "reports" / "euro_props_calib.json"))
    bar = {1: 0.82, 2: 0.78, 0: 0.0}[a.tier]
    H = history()
    MK = {"768": "points", "772": "rebounds", "770": "assists", "774": "threes"}
    now = dt.datetime.now(LAGOS).timestamp() + 1200
    sb = [e for e in sporty_all(2, "219") if "Euroleague" in e["_tour"] and e["estimateStartTime"] / 1000 > now]
    print(f"SportyBet: {len(sb)} Euroleague games to come")
    legs = []
    for e in sb:
        d = http(f"https://www.sportybet.com/api/ng/factsCenter/event?eventId={e['eventId']}&productId=3").get("data") or {}
        best, shown = None, 0
        for m in d.get("markets") or []:
            stat = MK.get(str(m.get("id")))
            for o in (m.get("outcomes") or []) if stat else []:
                x = re.match(r"(.+?), (.+?) (\d+)\+$", o.get("desc") or "")
                if not x or not o.get("odds"):
                    continue
                h = H.get(norm(f"{x.group(1)}, {x.group(2)}"))
                if not h or len(h) < 5:
                    continue
                avg = sum(g[stat] for g in h) / len(h)
                k, price = int(x.group(3)), float(o["odds"])
                b = round(0.05 * int(k / avg / 0.05), 2) if avg >= (0.5 if stat == "threes" else 1) else None
                c = CAL.get(f"{stat}|{size(stat, avg)}|{b:.2f}") if b is not None else None
                if not c or c["n_train"] < 200 or c["n_test"] < 200:
                    continue
                est = min(c["train"], c["test"])
                ok = est >= bar and est * price >= a.min_value
                if ok or (est * price >= 0.97 and shown < 4):
                    shown += 1
                    print(f"  {'PASS' if ok else 'near'} {e['homeTeamName'][:16]:16} {o['desc'][:28]:28} avg10 {avg:5.1f}  price {price:.2f}  real {est:.1%}  value {est * price:.3f}")
                if ok and (not best or (est, est * price) > (best["est"], best["est"] * best["price"])):
                    best = {"eventId": e["eventId"], "marketId": str(m["id"]), "specifier": m.get("specifier") or "", "outcomeId": o["id"],
                            "sport": "basketball", "type": f"basketball player {stat}", "game": f"{e['homeTeamName']} v {e['awayTeamName']}",
                            "pick": o["desc"], "tour": e["_tour"], "avg10": round(avg, 1), "est": round(est, 3), "price": price}
        if best:
            legs.append(best)
    for r in legs:
        r["now"] = price_now(r) or 0
    legs = [r for r in legs if r["est"] * r["now"] >= a.min_value][:30]
    ch = 1.0
    for r in legs:
        ch *= r["est"]
    print(f"\n{len(legs)} legs, all-win chance {ch:.1%}")
    res = {"legs": legs}
    if a.book and legs:
        code, odds, n = book(legs)
        res.update(code=code, odds=odds)
        print(f"BOOKED {code}: {n} legs, odds {odds}")
    out = HERE / "reports" / f"euro_props_picks{ {1: '', 2: '_t2', 0: '_value'}[a.tier] }_{dt.date.today()}.json"
    out.write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
    print("saved", out)


if __name__ == "__main__":
    if sys.argv[1] == "collect":
        collect(sys.argv[2], sys.argv[3])
    elif sys.argv[1] == "bt":
        bt()
    elif sys.argv[1] == "teambt":
        team_bt()
    else:
        ap = argparse.ArgumentParser()
        ap.add_argument("mode"); ap.add_argument("--tier", type=int, default=1)
        ap.add_argument("--min-value", type=float, default=1.02); ap.add_argument("--book", action="store_true")
        picks(ap.parse_args())
