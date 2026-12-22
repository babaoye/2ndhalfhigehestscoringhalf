"""Live tennis legs for UTR Pro Tennis Tour (men/women), WTA and WTA 125K from the SAME model as tennis_utr_backtest.py,
tiered ONLY from its results (reports/tennis_utr_calib.json; rerun the backtest to refresh the calibration).

Checks:
  - player matching is strict: SportyBet competitor id (sr:competitor:N) = Sportradar player uid in sr_tennis.db, AND
    the surname on SportyBet must equal the surname stored for that uid. Otherwise skipped (never guessed).
  - both players need >= 5 earlier results and >= 3 earlier matches with serve stats (same as the backtest).
  - tours covered: UTR Men, UTR Women, WTA, WTA 125K. United Cup women's singles use the WTA calibration but are capped
    at Tier 2 (not a WTA-category event). ITF, Challenger, ATP, doubles, exhibitions, simulated: no data -> skipped.
  - games markets (total games 189, player games 190/191, 1st set games 204) are tiered PER LINE (the family pool mixes
    easy and hard lines); winner (186), 1st set winner (202), correct score 2:0 (199), to win a set (192/193) and
    total sets (314) by market.
  - SportyBet's chance = outcome "probability" (no-margin). Rule: model - SportyBet in 0..0.15, price >= 1.20.
  - Tier 1 = the leg's band is at or above the market's Tier 1 threshold (every band up >= 82%, n >= 200, TEST >= 82%);
    Tier 2 = same at 78%. est = backtest real win rate of the band (pooled upward when the band has < 200 legs).
  - settlement (SportyBet rules): retirement / walkover -> undecided bets void; match tie-break = 3rd set = 1 game.
  - one leg per match (the highest est, then the biggest edge) so no game carries two legs.

  python tennis_utr_picks.py [--days 2] [--update] [--debug]
      --update first refreshes results (collect_sr_tennis.py results)
      -> reports/extra_picks_tennis_{today}.json
"""
import argparse, collections, datetime as dt, json, re, subprocess, sys, time, unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from book_favs import http, sporty_all, LAGOS
from tennis_utr_backtest import (Ratings, load, markets, p_over, apply, feats, band, mkey, BANDS, CALIB, POOL, GROUP)

HERE = Path(__file__).parent
CAL = json.loads(CALIB.read_text())
PLATT, CAL_T, STATUS = CAL["platt"], CAL["calib"], CAL["status"]


def plain(s):
    return re.sub(r"[^a-z ]", " ", unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()).split()


def tour_of(e):
    t = e.get("_tour", "")
    cat = t.split(" - ")[0].strip()
    if cat in POOL:
        return cat, False
    if cat == "United Cup":
        return "WTA", True     # women's singles only (players must be found in the women pool); Tier 2 cap
    return None, False


def est_of(key, b):
    C = CAL_T.get(key, {})
    w, n = C.get(b, [0, 0])
    if n >= 200:
        return w / n
    i = BANDS.index(b)
    w = sum(C.get(x, [0, 0])[0] for x in BANDS[i:]); n = sum(C.get(x, [0, 0])[1] for x in BANDS[i:])
    return w / n if n else None


def tier_of(key, b):
    st = STATUS.get(key) or {}
    i = BANDS.index(b)
    if st.get("tier1_from") and i >= BANDS.index(st["tier1_from"]):
        return 1
    if st.get("tier2_from") and i >= BANDS.index(st["tier2_from"]):
        return 2
    return None


def legs_of(m, mk, pe):
    """SportyBet market -> list of (kind, side, line, raw chance, elo chance, outcome)"""
    mid, spec = str(m.get("id")), m.get("specifier") or ""
    tl = re.search(r"total=([\d.]+)", spec)
    L = float(tl.group(1)) if tl else None
    out = []
    for o in m.get("outcomes") or []:
        d = (o.get("desc") or "").strip()
        if mid == "186" and d in ("Home", "Away"):
            r = mk["win"] if d == "Home" else 1 - mk["win"]
            out.append(("win", "A" if d == "Home" else "B", None, r, pe if d == "Home" else 1 - pe, o))
        elif mid == "202" and "setnr=1" in spec and d in ("Home", "Away"):
            r = mk["set1"] if d == "Home" else 1 - mk["set1"]
            out.append(("set1", "A" if d == "Home" else "B", None, r, pe if d == "Home" else 1 - pe, o))
        elif mid == "199" and "bestof:3" in spec and d in ("2:0", "0:2"):
            out.append(("cs20", "Yes", None, mk["cs20"], pe, o) if d == "2:0" else ("cs02", "Yes", None, mk["cs02"], 1 - pe, o))
        elif mid in ("192", "193") and d == "Yes":
            out.append(("aset", "Yes", None, mk["aset"], pe, o) if mid == "192" else ("bset", "Yes", None, mk["bset"], 1 - pe, o))
        elif mid == "314" and L == 2.5 and d.split()[:1] in (["Over"], ["Under"]):
            s = d.split()[0]
            out.append(("three", s, None, mk["three"] if s == "Over" else 1 - mk["three"], None, o))
        elif mid in ("189", "190", "191") or (mid == "204" and "setnr=1|" in spec):
            kind = {"189": "tot", "190": "ga", "191": "gb", "204": "s1"}[mid]
            s = d.split()[0] if d else ""
            if L is None or s not in ("Over", "Under"):
                continue
            po = p_over(mk[kind], L)
            out.append((kind, s, L, po if s == "Over" else 1 - po, None, o))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=2, help="today + tomorrow by default")
    ap.add_argument("--update", action="store_true")
    ap.add_argument("--debug", action="store_true")
    a = ap.parse_args()
    if a.update:
        subprocess.run([sys.executable, str(HERE / "collect_sr_tennis.py"), "results"], check=False)
    rows, ss = load()
    R = Ratings()
    names = {}
    for m in rows:
        if m["status"] == "finished":
            R.update(m["cat"], m["a"], m["b"], m["winner"], ss.get(m["mid"]), m["ts"])
        elif m["status"] == "retired":
            R.update(m["cat"], m["a"], m["b"], None, None, m["ts"])
        names[m["a"]], names[m["b"]] = m["home"], m["away"]
    newest = max(m["ts"] for m in rows if m["status"] == "finished")
    print(f"ratings from {len(rows)} singles rows, newest result {dt.datetime.fromtimestamp(newest, LAGOS):%Y-%m-%d %H:%M} Lagos")

    today = dt.datetime.now(LAGOS).date()
    end = dt.datetime.combine(today + dt.timedelta(days=a.days - 1), dt.time(23, 59), LAGOS).timestamp()
    now = time.time() + 15 * 60
    evs = [e for e in sporty_all(5, "186") if now <= e.get("estimateStartTime", 0) / 1000 <= end]
    skipped = collections.Counter()
    todo = []
    for e in evs:
        cat, capped = tour_of(e)
        if not cat:
            skipped[f"tour not covered ({e.get('_tour', '').split(' - ')[0]})"] += 1; continue
        if "/" in e.get("homeTeamName", "") + e.get("awayTeamName", ""):
            skipped["doubles"] += 1; continue
        pool = POOL[cat]
        ids = []
        for side in ("home", "away"):
            uid = pool + str(e.get(f"{side}TeamId", "")).split(":")[-1]
            sb, db = plain(e.get(f"{side}TeamName")), plain(names.get(uid))
            # SportyBet "Last, First" / Sportradar "Last, First": the surname part (before the comma) must match
            sbl = plain((e.get(f"{side}TeamName") or "").split(",")[0]); dbl = plain((names.get(uid) or "").split(",")[0])
            if not db or not sbl or sbl != dbl:
                ids = None; break
            ids.append(uid)
        if not ids:
            skipped["player not found / name mismatch"] += 1; continue
        if not R.ready(*ids):
            skipped["too little history"] += 1; continue
        todo.append((e, cat, capped, ids))
    print(f"{len(evs)} SportyBet tennis events in window, {len(todo)} with both players modelled")

    def detail(e):
        for i in range(3):
            try:
                d = http(f"https://www.sportybet.com/api/ng/factsCenter/event?eventId={e['eventId']}&productId=3").get("data") or {}
                if d.get("markets"):
                    return d
            except Exception:
                pass
            time.sleep(2 + 2 * i)
        return {}

    with ThreadPoolExecutor(6) as ex:
        dets = list(ex.map(lambda t: detail(t[0]), todo))
    legs = []
    for (e, cat, capped, (ua, ub)), d in zip(todo, dets):
        g = GROUP[cat]
        pa, pb = R.point(cat, ua, ub)
        pe = R.p_elo(ua, ub)
        mk = markets(pa, pb)
        best = None
        for m in d.get("markets") or []:
            for kind, side, line, raw, pel, o in legs_of(m, mk, pe):
                fam = mkey(kind, side)
                w = PLATT.get(f"{g}|{fam}")
                if not w or not (o.get("odds") and o.get("probability")) or not o.get("isActive", 1):
                    continue
                p = apply(w, feats(raw, pel))
                price, pb_ = float(o["odds"]), float(o["probability"])
                key = f"{g}|{fam}" + (f"|{line:g}" if line is not None else "")
                if a.debug and p >= .6:
                    print(f"   DBG {e['homeTeamName'][:18]:18} v {e['awayTeamName'][:18]:18} {key:38} {o.get('desc'):12} @{price:.2f} model {p:.0%} book {pb_:.0%}")
                if p < .70:
                    skipped["model below 70%"] += 1; continue
                b = band(p)
                t = tier_of(key, b)
                if not t:
                    skipped["band/line not validated"] += 1; continue
                if capped:
                    t = max(t, 2)
                if price < 1.20:
                    skipped["price below 1.20"] += 1; continue
                if not (0 <= p - pb_ <= .15):
                    skipped["model below SportyBet" if p < pb_ else "model > 15 pts above SportyBet"] += 1; continue
                est = est_of(key, b)
                leg = {"ko": dt.datetime.fromtimestamp(e["estimateStartTime"] / 1000, LAGOS).strftime("%Y-%m-%d %H:%M"),
                       "lg": e.get("_tour", ""), "game": f"{e['homeTeamName']} v {e['awayTeamName']}",
                       "market": m.get("desc") or str(m.get("id")), "pick": o.get("desc"), "price": price, "book": pb_,
                       "model": round(p, 4), "est": round(est, 4), "tier": t,
                       "type": f"tennis {'utr' if cat.startswith('UTR') else 'wta'} {fam}" + (f" {line:g}" if line is not None else ""),
                       "sport": "tennis", "eventId": e["eventId"], "marketId": str(m.get("id")),
                       "specifier": m.get("specifier") or "", "outcomeId": str(o.get("id"))}
                if best is None or (leg["tier"], -leg["est"], -(p - pb_)) < (best["tier"], -best["est"], -(best["model"] - best["book"])):
                    best = leg
        if best:
            legs.append(best)
    legs.sort(key=lambda r: (r["tier"], -r["est"]))
    print(f"{len(legs)} legs | Tier 1: {sum(r['tier'] == 1 for r in legs)} | Tier 2: {sum(r['tier'] == 2 for r in legs)}")
    print(f"skipped: {dict(skipped)}\n")
    for r in legs:
        print(f"  T{r['tier']} {r['ko'][5:]} {r['game'][:40]:40} {r['lg'][:30]:30} | {r['market'][:22]:22} {r['pick']:<10} "
              f"@{r['price']:.2f} | model {r['model']:.0%} SportyBet {r['book']:.0%} | backtest {r['est']:.1%}")
    out = HERE / "reports" / f"extra_picks_tennis_{today}.json"
    out.write_text(json.dumps(legs, indent=1))
    print("wrote", out)


if __name__ == "__main__":
    main()
