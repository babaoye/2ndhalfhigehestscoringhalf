"""All-markets audit (docs/PLAN.md step 1): settle every archived SportyBet price against the real result and report,
per market x line x outcome x price band, how often it won and what it returned.

Join: tracking/sportybet_archive/{day}/*.jsonl.gz (prices) + tracking/sportradar_results/{day}.jsonl.gz (results) on
eventId. Each outcome uses the LAST price captured before kick-off. Settled by sr_settle.py (football and basketball; checked
at 99.5% against SportyBet's own settlements, shots on target excepted, see validate_settle.py).

  python market_audit.py                 every archived day
  python market_audit.py --min-n=200     only print cells with at least 200 settled prices
Writes reports/market_audit.json (all cells) and prints coverage plus the cells that would pass Tier 1/2 at the price
they were offered: win rate >= 82% / 78% and win rate x average price >= 1.02 (rule 8).
"""
import collections, gzip, json, re, sys
from pathlib import Path

from sr_settle import state_for, settle_any, ret

HERE = Path(__file__).parent
ARCH = HERE.parent / "tracking" / "sportybet_archive"
RES = HERE.parent / "tracking" / "sportradar_results"
OUT = HERE / "reports" / "market_audit.json"
MIN_N = int(next((a.split("=")[1] for a in sys.argv if a.startswith("--min-n=")), 30))
NOISY = {"900393", "900546", "900547", "900550", "900654", "900655", "900318", "900652"}  # SOT: 3 of 10 disagreed
BANDS = [(1.0, 1.15), (1.15, 1.22), (1.22, 1.30), (1.30, 1.45), (1.45, 1.70), (1.70, 2.20), (2.20, 4.0), (4.0, 1e9)]


def band(o):
    for lo, hi in BANDS:
        if lo <= o < hi:
            return f"{lo:.2f}-{hi:.2f}" if hi < 1e8 else f"{lo:.2f}+"
    return "?"


def results():
    out = {}
    for f in sorted(RES.glob("*.jsonl.gz")):
        with gzip.open(f, "rt", encoding="utf-8") as fh:
            for line in fh:
                r = json.loads(line)
                out[r["eventId"]] = r
    return out


def last_prices():
    """{(eventId, mid, spec, outcome desc): (odds, p, meta)} from the last snapshot before kick-off"""
    best = {}
    meta = {}
    for day in sorted(p for p in ARCH.glob("*") if p.is_dir()):
        for f in sorted(day.glob("*.jsonl.gz")):
            with gzip.open(f, "rt", encoding="utf-8") as fh:
                for line in fh:
                    g = json.loads(line)
                    cap, start = g.get("captured") or 0, (g.get("start") or 0) / 1000
                    if start and cap > start:
                        continue  # captured after kick-off: live price, not used
                    meta[g["eventId"]] = (g.get("sport"), g.get("tour"), g.get("home"), g.get("away"))
                    for m in g.get("markets") or []:
                        for o in m.get("outcomes") or []:
                            if not o.get("active", 1) or not o.get("odds"):
                                continue
                            k = (g["eventId"], m["id"], m.get("specifier") or "", o["desc"])
                            if k not in best or best[k][0] <= cap:
                                best[k] = (cap, float(o["odds"]), float(o.get("p") or 0), m.get("desc"))
    return best, meta


def main():
    res = results()
    prices, meta = last_prices()
    states = {}
    cells = collections.defaultdict(lambda: {"n": 0, "w": 0.0, "ret": 0.0, "odds": 0.0, "p": 0.0, "np": 0, "games": set()})
    cover = collections.Counter()
    for (eid, mid, spec, desc), (cap, odds, p, mdesc) in prices.items():
        sport, tour, home, away = meta.get(eid, (None,) * 4)
        cover[(sport, "priced")] += 1
        r = res.get(eid)
        if not r or not r.get("timeline") and not r.get("info"):
            continue
        cover[(sport, "has result")] += 1
        if sport not in ("football", "basketball"):
            continue
        if eid not in states:
            states[eid] = state_for(sport, r.get("info"), r.get("timeline"), r.get("stats"))
        s = settle_any(sport, mid, spec, desc, states[eid], home, away)
        if s is None:
            cover[(sport, "unknown:" + mid)] += 1
            continue
        cover[(sport, "settled")] += 1
        if s == "V":
            continue
        # one cell per market + line + outcome label (team names in labels replaced by Home/Away)
        lab = desc.replace(home or "\0", "Home").replace(away or "\0", "Away")
        c = cells[(sport, mid, re.sub(r" [\d.]+$", "", (mdesc or "")).replace(home or "\0", "Home").replace(away or "\0", "Away"), spec if ("total" in spec or "hcp" in spec or "quarternr" in spec) else "", lab, band(odds))]
        c["n"] += 1
        c["w"] += 1.0 if s in ("W",) else 0.5 if s == "HW" else 0.0
        c["ret"] += ret(s, odds)
        c["odds"] += odds
        if p:
            c["p"] += p
            c["np"] += 1
        c["games"].add(eid)
    # coverage
    sports = sorted({k[0] for k in cover if k[0]})
    print("COVERAGE (prices before kick-off)")
    for sp in sports:
        pr, hr, se = cover[(sp, "priced")], cover[(sp, "has result")], cover[(sp, "settled")]
        print(f"  {sp:18s} priced {pr:8d}  with result {hr:8d}  settled {se:8d} ({se / max(1, hr):.0%} of those with result)")
    for sp in ("football", "basketball"):
        unk = sorted(((k[1][8:], v) for k, v in cover.items() if k[0] == sp and k[1].startswith("unknown:")), key=lambda x: -x[1])
        print(f"  {sp} unsettled, top market ids:", unk[:20])
    rows = []
    for (sport, mid, mdesc, spec, lab, bd), c in cells.items():
        n = c["n"]
        rows.append({"sport": sport, "market": mid, "desc": mdesc, "spec": spec, "outcome": lab, "band": bd, "n": n,
                     "games": len(c["games"]), "win": round(c["w"] / n, 4), "avg_odds": round(c["odds"] / n, 3),
                     "roi": round(c["ret"] / n - 1, 4), "sporty_p": round(c["p"] / c["np"], 4) if c["np"] else None,
                     "noisy": mid in NOISY})
    rows.sort(key=lambda r: (-r["n"]))
    OUT.write_text(json.dumps(rows, indent=0), encoding="utf-8")
    print(f"\n{len(rows)} cells -> {OUT}")
    print(f"\nCELLS with >= {MIN_N} settled prices and win >= 78% and win x price >= 1.02 (games = distinct matches)")
    for r in sorted(rows, key=lambda r: -r["win"] * r["avg_odds"]):
        if r["n"] >= MIN_N and r["win"] >= 0.78 and r["win"] * r["avg_odds"] >= 1.02:
            print(f"  {r['sport'][:4]} {r['market']:>7} {r['desc'][:38]:38s} {r['spec']:12s} {r['outcome'][:22]:22s} {r['band']:10s} n={r['n']:5d} "
                  f"games={r['games']:4d} win={r['win']:.1%} odds={r['avg_odds']:.2f} roi={r['roi']:+.1%}{' NOISY' if r['noisy'] else ''}")


if __name__ == "__main__":
    main()


def by_market(lo=1.15, hi=1.45, min_n=100):
    """pooled per sport x market for prices in [lo, hi): real win rate vs the price's implied chance"""
    rows = json.loads(OUT.read_text(encoding="utf-8"))
    agg = collections.defaultdict(lambda: [0, 0.0, 0.0, 0.0, set(), ""])
    for r in rows:
        lo_b = float(r["band"].split("-")[0].rstrip("+"))
        if not (lo <= lo_b < hi):
            continue
        a = agg[(r["sport"], r["market"])]
        a[0] += r["n"]; a[1] += r["win"] * r["n"]; a[2] += r["avg_odds"] * r["n"]; a[3] += (r["roi"] + 1) * r["n"]
        a[5] = r["desc"]
    print(f"\nPER MARKET, prices {lo}-{hi}, n >= {min_n}: real win vs implied (1/price)")
    out = []
    for (sp, mid), (n, w, o, rt, _, desc) in agg.items():
        if n >= min_n:
            out.append((rt / n - 1, sp, mid, desc, n, w / n, n / sum(1 / (o / n) for _ in [0]) if False else 1 / (o / n)))
    for roi, sp, mid, desc, n, win, imp in sorted(out, reverse=True):
        print(f"  {sp[:4]} {mid:>7} {desc[:44]:44s} n={n:5d} win={win:.1%} implied~{imp:.1%} roi={roi:+.1%}")


if __name__ == "__main__" and "--by-market" in sys.argv:
    by_market()
