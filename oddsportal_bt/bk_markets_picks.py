"""Live basketball half / quarter / team-total legs from bk_markets_bt.py (reports/bk_markets_calib.json).

Per SportyBet game: pf = favourite chance from Winner incl. OT (219, de-margined); T = SportyBet main total (225 line
nearest 50/50); S = main home handicap (223 nearest 50/50). Each SportyBet line is mapped to its backtest key; est =
lowest of TRAIN / TEST (n >= 200 each; for 2nd-half markets the worse of regular-time and incl.-OT versions).
Tier 1 = est >= 0.82 (Tier 2: 0.78), and est x price >= 1.02. One leg per game (highest est, then value).
Skips games already on today's basketball tickets.

    python bk_markets_picks.py [--to 2026-12-23] [--tier 1] [--max 30] [--book]
"""
import argparse, datetime as dt, glob, json, re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from book_favs import sporty_all, http, LAGOS
from book_batch import book, price_now

HERE = Path(__file__).parent
CAL = json.load(open(HERE / "reports" / "bk_markets_calib.json"))


def est(kind, names, b):
    vals = []
    for n in names:
        c = CAL.get(f"{kind}|{n}|{b}")
        if not c or c["n_train"] < 200 or c["n_test"] < 200:
            return None
        vals.append(min(c["train"], c["test"]))
    return min(vals)


def demarg2(a, b):
    return (1 / a) / (1 / a + 1 / b)


def spec(m, k):
    x = re.search(rf"{k}=(-?[\d.]+)", m.get("specifier") or "")
    return float(x.group(1)) if x else None


def detail(e):
    for _ in range(3):
        try:
            d = http(f"https://www.sportybet.com/api/ng/factsCenter/event?eventId={e['eventId']}&productId=3").get("data") or {}
            if d.get("markets"):
                return e, d
        except Exception:
            pass
    return e, {}


def main_line(ms, key):
    best = None
    for m in ms:
        o = [float(x["odds"]) for x in m.get("outcomes") or [] if x.get("odds")]
        v = spec(m, key)
        if len(o) == 2 and v is not None and (best is None or abs(demarg2(*o) - 0.5) < best[0]):
            best = (abs(demarg2(*o) - 0.5), v)
    return best[1] if best and best[0] < 0.08 else None


def legs_for(e, d, bar):
    ms = d.get("markets") or []
    by = {}
    for m in ms:
        by.setdefault(str(m["id"]), []).append(m)
    w = next(iter(by.get("219", [])), None)
    o = {x["desc"]: float(x["odds"]) for x in (w or {}).get("outcomes", []) if x.get("odds")}
    if "Home" not in o or "Away" not in o:
        return []
    ph = demarg2(o["Home"], o["Away"])
    fav = "Home" if ph >= 0.5 else "Away"
    pf = max(ph, 1 - ph)
    pb = f"{0.025 * int(pf / 0.025):.3f}"
    T = main_line(by.get("225", []), "total")
    S = main_line(by.get("223", []), "hcp") or 0.0
    side = lambda hs: "fav" if hs == fav else "dog"
    out = []

    def cand(m, oc, kind, names, b):
        if not oc.get("odds") or not oc.get("isActive", 1):
            return
        p = float(oc["odds"])
        v = est(kind, names, b)
        if v is not None and v >= bar and v * p >= 1.02:
            out.append({"eventId": e["eventId"], "marketId": str(m["id"]), "specifier": m.get("specifier") or "", "outcomeId": oc["id"],
                        "sport": "basketball", "type": f"basketball {names[0]}", "game": f"{e['homeTeamName']} v {e['awayTeamName']}",
                        "pick": f"{m.get('desc')}: {oc['desc']}", "tour": e["_tour"], "est": round(v, 3), "price": p,
                        "ko": dt.datetime.fromtimestamp(e["estimateStartTime"] / 1000, LAGOS).strftime("%a %H:%M")})

    res_map = {"1": "FT reg 1X2", "11": "FT reg DNB", "60": "1H 1X2", "64": "1H DNB", "83": "2H 1X2", "86": "2H DNB"}
    for mid, base in res_map.items():
        for m in by.get(mid, []):
            for oc in m.get("outcomes") or []:
                if oc["desc"] not in ("Home", "Away"):
                    continue
                kind = "1X2" if "1X2" in base else "DNB"
                per = base.split(" 1X2")[0].split(" DNB")[0]
                names = [f"{p} {kind} {side(oc['desc'])}" for p in (["2H reg", "2H incl OT"] if per == "2H" else [per])]
                cand(m, oc, "res", names, pb)
    for m in by.get("235", []) + by.get("302", []) + by.get("303", []):
        n = int(spec(m, "quarternr") or 0)
        for oc in m.get("outcomes") or []:
            hs = "Home" if oc["desc"].startswith("Home") else "Away" if oc["desc"].startswith("Away") else None
            if not hs or not n:
                continue
            if m["id"] == "303" or str(m["id"]) == "303":
                h = spec(m, "hcp")
                if h is None or abs(abs(h) - 0.5) > 1e-9:
                    continue
                line = h if hs == "Home" else -h
                nm = f"Q{n} +0.5 {side(hs)}" if line > 0 else f"Q{n} 1X2 {side(hs)}"
            else:
                nm = f"Q{n} {'1X2' if str(m['id']) == '235' else 'DNB'} {side(hs)}"
            cand(m, oc, "res", [nm], pb)
    for mid, hs in (("48", "Home"), ("49", "Away")):
        for m in by.get(mid, []):
            for oc in m.get("outcomes") or []:
                if oc["desc"] == "No":
                    cand(m, oc, "res", [f"{side(hs)} win both halves No (reg)", f"{side(hs)} win both halves No (incl OT)"], pb)
    for mid, hs in (("1313", "Home"), ("1314", "Away")):
        for m in by.get(mid, []):
            for oc in m.get("outcomes") or []:
                if oc["desc"] == "No":
                    cand(m, oc, "res", [f"{side(hs)} win all quarters No"], pb)
    for m in by.get("1199", []):
        for oc in m.get("outcomes") or []:
            if oc["desc"] == "No":
                cand(m, oc, "res", ["any team all quarters No"], pb)
    for m in by.get("1203", []):
        for oc in m.get("outcomes") or []:
            if oc["desc"] == "None":
                cand(m, oc, "res", ["any team all quarters No"], pb)
    for m in by.get("47", []):
        for oc in m.get("outcomes") or []:
            if oc["desc"] == f"{fav}/{fav}":
                cand(m, oc, "res", ["HT/FT fav/fav"], pb)
    if T:
        eh, ea = (T - S) / 2, (T + S) / 2
        tot = []
        for m in by.get("90", []):
            tot.append((m, ["2H total reg", "2H total incl OT"], T / 2))
        for m in by.get("236", []):
            n = int(spec(m, "quarternr") or 0)
            if n:
                tot.append((m, [f"Q{n} total"], T / 4))
        for m in by.get("1193", []):
            tot.append((m, ["highest quarter"], T / 4))
        for m in by.get("1195", []):
            tot.append((m, ["lowest quarter"], T / 4))
        for m in by.get("69", []):
            tot.append((m, ["team 1H home"], eh / 2))
        for m in by.get("70", []):
            tot.append((m, ["team 1H away"], ea / 2))
        for m in by.get("756", []):
            tot.append((m, ["team Q1 home"], eh / 4))
        for m in by.get("757", []):
            tot.append((m, ["team Q1 away"], ea / 4))
        for m, names, ex in tot:
            L = spec(m, "total")
            if L is None or ex <= 0:
                continue
            rb = f"{0.02 * int(L / ex / 0.02 + 1e-9):.2f}"
            for oc in m.get("outcomes") or []:
                ou = "Over" if oc["desc"].startswith("Over") else "Under" if oc["desc"].startswith("Under") else None
                if ou:
                    cand(m, oc, "tot", [f"{n} {ou}" for n in names], rb)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--to", default=str(dt.date.today() + dt.timedelta(days=1)))
    ap.add_argument("--tier", type=int, default=1)
    ap.add_argument("--max", type=int, default=30)
    ap.add_argument("--book", action="store_true")
    a = ap.parse_args()
    bar = 0.82 if a.tier == 1 else 0.78
    end = dt.datetime.combine(dt.date.fromisoformat(a.to), dt.time(23, 59), LAGOS)
    now = dt.datetime.now(LAGOS) + dt.timedelta(minutes=20)
    taken = set()
    for f in glob.glob(str(HERE / "reports" / f"*_{dt.date.today()}.json")):
        if any(k in f for k in ("bk_props_tickets", "bk_alt_picks_t2", "bk_markets_picks")):
            taken |= set(re.findall(r"sr:match:\d+", open(f, encoding="utf-8").read()))
    evs = [e for e in sporty_all(2, "219") if now <= dt.datetime.fromtimestamp(e["estimateStartTime"] / 1000, LAGOS) <= end and e["eventId"] not in taken]
    print(f"{len(evs)} SportyBet basketball games to {a.to} (skipping {len(taken)} games already on today's tickets)")
    with ThreadPoolExecutor(6) as ex:
        det = list(ex.map(detail, evs))
    legs = []
    for e, d in det:
        c = legs_for(e, d, bar)
        if c:
            legs.append(max(c, key=lambda r: (r["est"], r["est"] * r["price"])))
    print(f"{len(legs)} games with a Tier {a.tier} leg")
    for r in legs:
        r["now"] = price_now(r) or 0
    legs = sorted([r for r in legs if r["est"] * r["now"] >= 1.02], key=lambda r: -r["est"])[: a.max]
    ch = odds = 1.0
    for r in legs:
        ch *= r["est"]; odds *= r["now"]
        print(f"  {r['ko']} {r['game'][:40]:40} {r['pick'][:44]:44} {r['now']:.2f}  real {r['est']:.1%}  value {r['est'] * r['now']:.3f}")
    print(f"{len(legs)} legs, odds {odds:,.2f}, all-win chance {ch:.1%} (1 in {1 / ch:,.0f})" if legs else "no legs")
    res = {"legs": legs, "chance": ch}
    if a.book and legs:
        if 1 / ch > 4800:
            print("!! worse than 1 in 4,800 -> not booked")
        else:
            code, o, n = book(legs)
            res.update(code=code, odds=o)
            print(f"BOOKED {code}: {n} legs, odds {o}")
    out = HERE / "reports" / f"bk_markets_picks{'' if a.tier == 1 else '_t2'}_{dt.date.today()}.json"
    out.write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
    print("saved", out)


if __name__ == "__main__":
    main()
