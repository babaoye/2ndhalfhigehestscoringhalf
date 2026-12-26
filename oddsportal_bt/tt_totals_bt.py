"""Table tennis points markets at SportyBet's REAL prices: archive (sporty_archive.py) x Sportradar results.

Question (user 26 Dec 2026, from winning slips of 'Total points Under 78.5 @1.77'): do SportyBet's table tennis
points markets pay more than they win? Every archived game's LAST snapshot before the start is joined to its real
points per game (Sportradar match_info periods p1..p5), then each outcome is settled.

Markets: 238 Total points (match), 247 1st game total points, 237 Point handicap (match), 246 1st game point
handicap, 900103/900104 player total points (match), 900106/900107 player 1st game total points, 900105 total
points odd/even. Results: tracking/sportradar_results (daily saver) + tracking/tt/match_info.jsonl.gz (fetched here
for archived games the saver missed, from SportyBet's own event page gameScore; one request per game, cached).

Prints, per market and side and price band: n, win rate, break-even (1/price) and return per 1 unit staked.
TRAIN/TEST = older/newer half by start time.
    python tt_totals_bt.py            (fetches missing results first)
    python tt_totals_bt.py --no-fetch
"""
import collections, glob, gzip, json, re, sys, time, urllib.parse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from book_favs import http

HERE = Path(__file__).parent
ARCH = HERE.parent / "tracking" / "sportybet_archive"
SRR = HERE.parent / "tracking" / "sportradar_results"
OUT = HERE.parent / "tracking" / "tt"
CACHE = OUT / "match_info.jsonl.gz"
SR = "https://stats.fn.sportradar.com/sportybet/en/Europe:Berlin/gismo/"
MK = {"238", "247", "237", "246", "900103", "900104", "900106", "900107", "900105"}


def games(sport="table-tennis"):
    """per game: the latest pre-start snapshot of EACH market (markets thin out close to the start)"""
    out = {}
    for f in sorted(glob.glob(str(ARCH / "*" / f"*_{sport}.jsonl.gz"))):
        for l in gzip.open(f, "rt", encoding="utf-8"):
            r = json.loads(l)
            if r.get("captured", 0) * 1000 >= r["start"]:
                continue
            g = out.setdefault(r["eventId"], {k: r[k] for k in ("eventId", "tour", "home", "away", "start")} | {"mk": {}})
            for m in r["markets"]:
                key = (str(m["id"]), m.get("specifier"))
                if key not in g["mk"] or r["captured"] >= g["mk"][key][0]:
                    g["mk"][key] = (r["captured"], m)
    for g in out.values():
        g["markets"] = [m for _, m in g.pop("mk").values()]
    return out


def periods_of(info):
    m = (info or {}).get("match") or {}
    st = (m.get("status") or {})
    if not (st.get("_id") or 0) >= 100:
        return None
    p = m.get("periods") or {}
    sets = [(p[k]["home"], p[k]["away"]) for k in ("p1", "p2", "p3", "p4", "p5", "p6", "p7") if k in p and p[k]]
    return sets or None


def load_results():
    res = {}
    for f in sorted(SRR.glob("*.jsonl.gz")):
        for l in gzip.open(f, "rt", encoding="utf-8"):
            r = json.loads(l)
            ps = periods_of(r.get("info"))
            if ps:
                res[r["eventId"]] = ps
    if CACHE.exists():
        for l in gzip.open(CACHE, "rt", encoding="utf-8"):
            r = json.loads(l)
            if r.get("sets"):
                res[r["eventId"]] = r["sets"]
    return res


def fetch_missing(g, res):
    now = time.time() * 1000
    todo = [e for e, r in g.items() if e not in res and r["start"] < now - 3 * 3600e3]
    print(f"fetching {len(todo)} missing results from Sportradar", flush=True)

    def one(eid):
        """SportyBet's own event page keeps gameScore for ended matches (works for every id format)"""
        try:
            d = http("https://www.sportybet.com/api/ng/factsCenter/event?eventId=" + urllib.parse.quote(eid) + "&productId=3", tries=2).get("data") or {}
        except Exception:
            return eid, None
        if d.get("matchStatus") != "Ended" or not d.get("gameScore"):
            return eid, None
        try:
            return eid, [tuple(int(x) for x in gs.split(":")) for gs in d["gameScore"]]
        except ValueError:
            return eid, None

    OUT.mkdir(parents=True, exist_ok=True)
    n = 0
    with ThreadPoolExecutor(6) as ex, gzip.open(CACHE, "at", encoding="utf-8") as fh:
        for eid, sets in ex.map(one, todo):
            if sets:
                res[eid] = sets
                fh.write(json.dumps({"eventId": eid, "sets": sets}) + "\n")
                n += 1
    print(f"  got {n}", flush=True)


def settle(mid, spec, desc, sets, home, away):
    """True / False / None (unknown or void)"""
    sp = dict(x.split("=") for x in (spec or "").split("|") if "=" in x)
    tot = sum(a + b for a, b in sets)
    hp, ap = sum(a for a, _ in sets), sum(b for _, b in sets)
    g1 = sets[0]
    if mid in ("238", "247", "900103", "900104", "900106", "900107"):
        L = float(sp["total"])
        v = {"238": tot, "247": g1[0] + g1[1], "900103": hp, "900104": ap, "900106": g1[0], "900107": g1[1]}[mid]
        return (v > L) if desc.startswith("Over") else (v < L) if desc.startswith("Under") else None
    if mid in ("237", "246"):
        h = float(sp["hcp"])
        d = (hp - ap) if mid == "237" else (g1[0] - g1[1])
        return (d + h > 0) if desc.startswith("Home") else (d + h < 0) if desc.startswith("Away") else None
    if mid == "900105":
        return (tot % 2 == 1) if desc == "Odd" else (tot % 2 == 0) if desc == "Even" else None
    return None


def main():
    g = games()
    res = load_results()
    if "--no-fetch" not in sys.argv:
        fetch_missing(g, res)
    rows = []
    for eid, r in g.items():
        sets = res.get(eid)
        if not sets:
            continue
        for m in r["markets"]:
            mid = str(m["id"])
            if mid not in MK:
                continue
            outs = [o for o in m["outcomes"] if float(o.get("odds") or 0) > 1]
            if len(outs) != 2:
                continue
            s = sum(1 / float(o["odds"]) for o in outs)
            for o in outs:
                w = settle(mid, m.get("specifier"), o["desc"], sets, r["home"], r["away"])
                if w is None:
                    continue
                side = re.sub(r"[-+]?\d+(\.\d+)?|[()]", "", o["desc"]).strip()
                rows.append({"t": r["start"], "tour": r["tour"], "mk": f"{mid} {m['desc'] if not mid.startswith('9001') or mid == '900105' else 'player ' + ('home' if mid in ('900103', '900106') else 'away') + (' 1st game' if mid in ('900106', '900107') else '') + ' total points'}",
                             "side": side, "odds": float(o["odds"]), "p": 1 / float(o["odds"]) / s, "won": w, "spec": m.get("specifier"), "eid": eid})
    print(f"{len(g)} archived TT games, {sum(1 for e in g if e in res)} with results, {len(rows)} settled outcomes\n")
    cut = sorted(r["t"] for r in rows)[len(rows) // 2] if rows else 0
    by = collections.defaultdict(list)
    for r in rows:
        mk = re.sub(r" - \d+$", "", r["mk"])
        mk = re.sub(r"^900\d+ [^,]+?, [^ ]+ ", "", mk)
        by[(mk, r["side"])].append(r)
    for k in sorted(by):
        L = by[k]
        games_n = len({r["eid"] for r in L})
        print(f"== {k[0]} | {k[1]}   ({len(L)} outcomes, {games_n} games)")
        bands = collections.defaultdict(list)
        for r in L:
            bands[min(int(r["p"] * 10), 9) / 10].append(r)
        for b in sorted(bands):
            R = bands[b]
            n, w = len(R), sum(r["won"] for r in R)
            ret = sum(r["odds"] for r in R if r["won"]) / n
            tr = [r for r in R if r["t"] < cut]; te = [r for r in R if r["t"] >= cut]
            f = lambda X: f"{sum(r['won'] for r in X) / len(X):.1%}({len(X)})" if X else "-"
            print(f"  fair {b:.1f}-{b + .1:.1f}: n={n:5d} won {w / n:6.1%}  SportyBet fair {sum(r['p'] for r in R) / n:6.1%}"
                  f"  avg @{sum(r['odds'] for r in R) / n:5.2f}  return/unit {ret:5.3f}  TRAIN {f(tr)} TEST {f(te)}")
    # per-league view of the slip's market: match total Under
    print("\n== match Total points UNDER by league")
    lg = collections.defaultdict(list)
    for r in rows:
        if r["mk"].startswith("238") and r["side"] == "Under":
            lg[r["tour"]].append(r)
    for t, R in sorted(lg.items(), key=lambda kv: -len(kv[1])):
        n = len(R)
        print(f"  {t[:36]:36} n={n:5d} won {sum(r['won'] for r in R) / n:6.1%}  fair {sum(r['p'] for r in R) / n:6.1%}"
              f"  return/unit {sum(r['odds'] for r in R if r['won']) / n:5.3f}")
    json.dump(rows, gzip.open(OUT / "tt_settled.json.gz", "wt", encoding="utf-8"))


if __name__ == "__main__":
    main()
