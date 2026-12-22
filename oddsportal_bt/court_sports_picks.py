"""Live legs for BASKETBALL, VOLLEYBALL and HANDBALL, scored with the SAME engines and fitted numbers as
court_sports_backtest.py and tiered ONLY from its results (reports/court_sports_calib.json, incl. the "anchor"
selection test written by court_sports_anchor.py).

Checks:
  - competition: SportyBet tournament -> Flashscore competition via tracking/fs_sports/comp_map.json; competitions
    without our data are skipped (no ratings).
  - strict game matching: the SportyBet event must match ONE Flashscore fixture of that competition (status
    scheduled, start within 3 h) with both team names similar; otherwise skipped and counted. The team ids then come
    from Flashscore, so ratings are never attached to the wrong team.
  - price >= 1.20 (<= 1.70), SportyBet chance = the outcome's "probability" (its no-margin chance); our model must be
    0..0.15 above it.
  - tier: band passes the project rule (Tier 1: every band up >= 82% with n >= 200 and TEST >= 82%; Tier 2 >= 78%),
    capped by the competition row (needs >= 100 legs at >= 82% for Tier 1) and by the selection ("anchor") test
    where one exists (selected legs vs the bookmaker must also pass, else Tier 2 / excluded; the band estimate becomes
    the lower of the two). Volleyball and handball are capped at Tier 2 (selection test underpowered, see SELECTION_CAP).
  - the value gate (backtest rate x price >= 1.02) is applied by longshot.py / book_batch; this script only prints it.

  python court_sports_picks.py [--to YYYY-MM-DD] [--debug]
      -> reports/extra_picks_court_{today}.json
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import difflib
import json
import re
import sqlite3
import time
import unicodedata

import court_sports_backtest as B
from book_favs import http, sporty_all, LAGOS

HERE = B.HERE
CAL = json.loads(B.OUT.read_text())
CMAP = json.loads((HERE.parent / "tracking" / "fs_sports" / "comp_map.json").read_text(encoding="utf-8"))
SPORT_ID = {"basketball": 2, "volleyball": 23, "handball": 6}
MIN_P, MAX_P = 1.20, 1.70
# 1X2 regular time comes from the same margin model as Winner incl. OT, so it inherits that selection test
ANCHOR_ALIAS = {"1X2 reg home": "winner incl OT home", "1X2 reg away": "winner incl OT away"}
# no trustworthy pre-match prices for these sports, so the selection test is underpowered (20-50 legs per band) and
# basketball showed the effect is large (selected legs win at the BOOK's rate): every leg is capped at Tier 2.
SELECTION_CAP = {"volleyball", "handball"}


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]", " ", s).split()


GENERIC = {"fc", "bc", "bk", "kk", "vc", "hc", "hk", "hbc", "sc", "cb", "club", "basket", "basketball", "volley",
           "volleyball", "handball", "haandbold", "w", "women", "the", "de", "of", "and", "sport", "sports"}


def nsim(a, b):
    ta, tb = [t for t in norm(a) if t not in GENERIC], [t for t in norm(b) if t not in GENERIC]
    if not ta or not tb:
        return 0.0
    s = difflib.SequenceMatcher(None, " ".join(ta), " ".join(tb)).ratio()
    short, long_ = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
    if all(any(x == y or (len(x) >= 4 and y.startswith(x)) for y in long_) for x in short):
        s = max(s, 0.9)
    return s


def tier_of(sport, market, p, comp):
    """(tier, est, why) from the backtest verdicts; tier None = not allowed"""
    V = CAL[sport]["verdict"].get(market)
    if not V:
        return None, None, "market not tested"
    b = B.band(p)
    w, n = V["all"][b]
    if n < 200:
        return None, None, "band n<200"
    est = w / n
    t = None
    if V["tier1_from"] and B.BANDS.index(b) >= B.BANDS.index(V["tier1_from"]):
        t = 1
    elif V["tier2_from"] and B.BANDS.index(b) >= B.BANDS.index(V["tier2_from"]) and est >= .78:
        t = 2
    if not t:
        return None, est, "band not validated"
    # competition row
    key = "t1" if t == 1 else "t2"
    cw, cn = V["comps"].get(key, {}).get(comp, [0, 0])
    if cn >= 100 and cw / cn < .78:
        return None, est, "competition weak (<78%)"
    if t == 1 and not (cn >= 100 and cw / cn >= .82):
        t = 2
        if not V["tier2_from"] or B.BANDS.index(b) < B.BANDS.index(V["tier2_from"]) or est < .78:
            return None, est, "competition capped, band not Tier 2"
    # selection (anchor) test vs the bookmaker
    A = CAL.get("anchor", {}).get(sport, {}).get(ANCHOR_ALIAS.get(market, market))
    if sport in SELECTION_CAP:
        t = max(t, 2)   # tier numbers: 2 is the weaker tier
    if A:
        aw, an = A["all"][b]
        if an >= 50 and aw / an < .78:
            return None, est, f"selection test weak ({aw}/{an})"
        if t == 1 and not (A["tier1_from"] and B.BANDS.index(b) >= B.BANDS.index(A["tier1_from"])):
            t = 2
        if t == 2 and not (A["tier2_from"] and B.BANDS.index(b) >= B.BANDS.index(A["tier2_from"])):
            return None, est, "selection test not passed"
        est = min(est, aw / an) if an >= 50 else est
    return t, est, ""


def state(sport):
    """ratings after every finished game in the database"""
    G = B.load(sport)
    r = CAL[sport]
    if sport == "volleyball":
        E = B.Sets(r["k"])
        for g in G:
            E.update(g["comp"], g["season"], g["h"], g["a"], g["P"])
        return dict(E=E)
    E = B.Points(r["k"], sd0=(18.0, 13.0) if sport == "basketball" else (6.5, 5.5))
    for g in G:
        E.update(g["comp"], g["season"], g["h"], g["a"], g["rh"], g["ra"])
    st = dict(E=E, QQ={k: B.Q(v) for k, v in r["fit"].items()})
    if sport == "handball" and r.get("h1"):
        E1 = B.Points(r["h1"]["k"], sd0=(6.5, 5.5))
        for g in G:
            E1.update(g["comp"], g["season"], g["h"], g["a"], g["h1h"], g["h1a"])
        st.update(E1=E1, Q1=B.Q(r["h1"]["mar"]))
    return st


def fixtures(sport):
    c = sqlite3.connect(f"file:{B.DB}?mode=ro", uri=True)
    F = collections.defaultdict(list)
    lo = time.time() - 86400
    for comp, season, ts, hn, an, h, a in c.execute(
            "select comp, season, ts, home, away, home_id, away_id from matches where sport=? and status='scheduled'"
            " and ts > ?", (sport, lo)):
        F[comp].append(dict(comp=comp, season=season, ts=ts, hn=hn, an=an, h=h, a=a))
    return F


def find_fixture(F, comp, e):
    ts = e["estimateStartTime"] / 1000
    cands = []
    for f in F.get(comp, ()):
        if abs(f["ts"] - ts) <= 3 * 3600:
            sh, sa = nsim(e["homeTeamName"], f["hn"]), nsim(e["awayTeamName"], f["an"])
            if sh >= 0.5 and sa >= 0.5:
                cands.append((sh + sa, f))
    cands.sort(key=lambda x: -x[0])
    if not cands or (len(cands) > 1 and cands[1][0] > cands[0][0] - 0.3):
        return None
    return cands[0][1]


def model_probs(sport, st, f):
    """{(marketId, outcome desc pattern) handled in legs()} -> dict of market name -> p, plus helpers"""
    E = st["E"]
    pr = E.predict(f["comp"], f["season"], f["h"], f["a"])
    if pr is None:
        return None
    if sport == "volleyball":
        r = CAL["volleyball"]
        return {m: B.calmap_apply(r["cal"][m], p) for m, p in B.vb_raw(pr).items()}
    mh, ma, sT, sM = pr
    out = dict(B.markets_points(sport, st["QQ"], mh - ma, mh + ma, sT, sM))
    out.pop("_alt", None)
    out["_pred"] = (mh + ma, mh - ma, sT, sM)
    if sport == "handball" and "E1" in st:
        p1 = st["E1"].predict(f["comp"], f["season"], f["h"], f["a"])
        if p1:
            out.update(B.markets_h1(st["Q1"], p1[0] - p1[1], p1[3]))
    return out


def outcome_market(sport, mid, desc, spec, P):
    """SportyBet outcome -> (our market name, our chance) or None"""
    d = (desc or "").strip()
    if sport == "basketball":
        if mid == "219" and d in ("Home", "Away"):
            m = f"winner incl OT {d.lower()}"; return m, P[m]
        if mid == "1" and d in ("Home", "Away"):
            m = f"1X2 reg {d.lower()}"; return m, P[m]
        pt, pm, sT, sM = P["_pred"]
        QQ = P["_QQ"]
        if mid == "225":
            x = re.match(r"(Over|Under) ([\d.]+)$", d)
            if x:
                L = float(x.group(2)); po = B.line_p(QQ, "tot_fin", pt, sT, L)
                return f"total incl OT {x.group(1).lower()}", po if x.group(1) == "Over" else 1 - po
        if mid == "223":
            x = re.match(r"(Home|Away) \(([+-]?[\d.]+)\)$", d)
            if x:
                h = float(x.group(2))           # handicap of the backed team
                if x.group(1) == "Home":         # margin + h > 0  <=> margin > -h
                    p = B.line_p(QQ, "mar_fin", pm, sM, -h)
                else:                            # -margin + h > 0 <=> margin < h
                    p = 1 - B.line_p(QQ, "mar_fin", pm, sM, h)
                return f"handicap incl OT {'plus' if h > 0 else 'minus'}", p
        return None
    if sport == "volleyball":
        if mid == "186" and d in ("Home", "Away"):
            m = f"winner {d.lower()}"; return m, P[m]
        if mid == "202" and spec == "setnr=1" and d in ("Home", "Away"):
            m = f"1st set {d.lower()}"; return m, P[m]
        if mid == "314":
            if d == "Over 3.5":
                return "sets over 3.5", P["sets over 3.5"]
            if d == "Under 4.5":
                return "sets under 4.5", P["sets under 4.5"]
        if mid == "525" and d == "Yes":
            return "sets over 3.5", P["sets over 3.5"]
        if mid == "526" and d == "No":
            return "sets under 4.5", P["sets under 4.5"]
        if mid in ("192", "193") and d == "Yes":
            m = f"{'home' if mid == '192' else 'away'} win a set"; return m, P[m]
        if mid in ("850", "851", "852", "853") and d == "No":  # <team> to win exactly 1 / 2 set(s): No
            m = f"{'home' if mid in ('850', '852') else 'away'} exactly {'1 set' if mid in ('850', '851') else '2 sets'} No"
            return m, P.get(m)
        if mid == "188":
            x = re.match(r"(Home|Away) \(([+-]1\.5)\)$", d)
            if x:
                m = f"{x.group(1).lower()} {x.group(2)} sets"; return m, P.get(m)
        return None
    if sport == "handball":
        if mid == "1" and d in ("Home", "Away", "Draw"):
            m = f"1X2 {d.lower()}"; return m, P[m]
        if mid == "10":
            m = {"Home or Draw": "DC 1X", "Draw or Away": "DC X2", "Home or Away": "DC 12"}.get(d)
            return (m, P[m]) if m else None
        if mid == "60" and d in ("Home", "Away") and f"1H {d.lower()}" in P:
            m = f"1H {d.lower()}"; return m, P[m]
    return None


def main():
    ap = argparse.ArgumentParser()
    today = dt.datetime.now(LAGOS).date()
    ap.add_argument("--to", default=str(today + dt.timedelta(days=1)))
    ap.add_argument("--debug", action="store_true")
    a = ap.parse_args()
    end = dt.datetime.combine(dt.date.fromisoformat(a.to), dt.time(23, 59), LAGOS).timestamp()
    now = time.time() + 30 * 60
    legs, skipped = [], collections.Counter()
    for sport, sid in SPORT_ID.items():
        comp_of = {x["sportybet"]: x["fs_path"] for x in CMAP if x["sport"] == sport and x.get("fs_path")}
        st, F = state(sport), fixtures(sport)
        evs = [e for e in sporty_all(sid) if now <= e.get("estimateStartTime", 0) / 1000 <= end]
        n_ok = 0
        for e in evs:
            comp = comp_of.get(e["_tour"])
            if not comp:
                skipped[f"{sport}: competition not in our data"] += 1; continue
            f = find_fixture(F, comp, e)
            if not f:
                skipped[f"{sport}: no unique Flashscore fixture"] += 1
                if a.debug:
                    print("   no fixture:", e["_tour"], e["homeTeamName"], "v", e["awayTeamName"])
                continue
            if a.debug:
                print(f"   match: {e['homeTeamName']} v {e['awayTeamName']}  ->  {f['hn']} v {f['an']}")
            P = model_probs(sport, st, f)
            if not P:
                skipped[f"{sport}: too little history"] += 1; continue
            P["_QQ"] = st.get("QQ")
            n_ok += 1
            d = http(f"https://www.sportybet.com/api/ng/factsCenter/event?eventId={e['eventId']}&productId=3").get("data") or {}
            time.sleep(0.25)
            for m in d.get("markets") or []:
                mid, spec = str(m.get("id")), m.get("specifier") or ""
                for o in m.get("outcomes") or []:
                    if not (o.get("odds") and o.get("probability") and o.get("isActive", 1)):
                        continue
                    hit = outcome_market(sport, mid, o.get("desc"), spec, P)
                    if not hit or hit[1] is None:
                        continue
                    mk, p = hit
                    price, pb = float(o["odds"]), float(o["probability"])
                    if a.debug and p >= .7:
                        print(f"    DBG {sport} {e['homeTeamName'][:18]} v {e['awayTeamName'][:18]} {m.get('desc')} {o.get('desc')} "
                              f"@{price} model {p:.2f} SB {pb:.2f}")
                    if price < MIN_P or price > MAX_P:
                        skipped["price outside 1.20-1.70"] += 1; continue
                    if p < 0.70:
                        skipped["model below 70%"] += 1; continue
                    if not 0 <= p - pb <= 0.15:
                        skipped["model more than 15 pts above SportyBet" if p > pb else "model below SportyBet"] += 1; continue
                    t, est, why = tier_of(sport, mk, p, comp)
                    if not t:
                        skipped[why] += 1; continue
                    legs.append({"ko": dt.datetime.fromtimestamp(e["estimateStartTime"] / 1000, LAGOS).strftime("%Y-%m-%d %H:%M"),
                                 "lg": e["_tour"], "game": f"{e['homeTeamName']} v {e['awayTeamName']}",
                                 "market": m.get("desc"), "pick": o.get("desc"), "price": price, "book": pb,
                                 "model": round(p, 4), "est": round(est, 4), "tier": t, "type": f"{sport} {mk}",
                                 "sport": sport, "eventId": e["eventId"], "marketId": mid, "specifier": spec,
                                 "outcomeId": o["id"]})
        print(f"{sport}: {len(evs)} SportyBet events to {a.to}, {n_ok} matched and rated")
    best = {}   # one line per game and leg type: the highest price that still qualifies
    for r in legs:
        k = (r["eventId"], r["type"])
        if k not in best or r["price"] > best[k]["price"]:
            best[k] = r
    legs = sorted(best.values(), key=lambda r: (r["tier"], -r["est"]))
    print(f"{len(legs)} legs | Tier 1: {sum(r['tier'] == 1 for r in legs)} | skipped: {dict(skipped)}\n")
    for r in legs:
        gate = "ok" if r["est"] * r["price"] >= 1.02 else "FAILS value gate"
        print(f"  T{r['tier']} {r['ko'][5:]} {r['game'][:40]:40} | {r['market'][:28]:28} {r['pick'][:14]:14} @{r['price']:.2f} | "
              f"model {r['model']:.0%} SB {r['book']:.0%} | backtest {r['est']:.1%} | value {r['est'] * r['price']:.3f} {gate}")
    (HERE / "reports" / f"extra_picks_court_{today}.json").write_text(json.dumps(legs, indent=1))
    print("->", HERE / "reports" / f"extra_picks_court_{today}.json")


if __name__ == "__main__":
    main()
