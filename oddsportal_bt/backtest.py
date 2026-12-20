"""Backtest betting rules on OddsPortal historical odds (football + basketball).

  python backtest.py quick --sport football --market OU_1H --sel over --line 0.5 --min-prob 0.70
  python backtest.py quick --sport basketball --market OU_1H --sel over --line main --price bk:417
  python backtest.py run strategies/football.json            # every strategy in a file
  python backtest.py scan --sport football                     # every market x selection x price band
  python backtest.py quick ... --acca 4                        # also simulate 4-leg tickets per day
  python backtest.py quick ... --csv out.csv                   # dump every bet

Honesty rules built in:
  * a rule only sees what was known when the bet is placed: `timing=close` uses closing prices (and may use
    the open->close move); `timing=open` uses opening prices only.
  * "expected" win rate = the bookmakers' own de-vigged probability; a rule only has an edge if it wins MORE
    often than that, and only makes money if it beats the margin too.
  * results are split into the first and second half of the period (by date) - a rule that only works in one
    half is probably luck. `scan` tests many rules at once, so it prints a multiple-testing threshold.
  * `--price max` (best price across books) cannot be bet at one account; it is reported, not trusted.
"""
import argparse, datetime as dt, json, math, re, sys
from collections import defaultdict
from pathlib import Path

import store
from markets import MARKETS, scope_score, settle, fair_probs, fair_total

HERE = Path(__file__).parent


# ------------------------------------------------------------------ data
def load(con, sport, market, date_from=None, date_to=None, leagues=None):
    """Returns list of (match_row, {line: {"close": {...}, "open": {...}}}) for matches with this market."""
    bt, sc, outcomes, has_line = MARKETS[sport][market]
    q = """SELECT m.*, o.line, o.close, o.open FROM matches m JOIN odds o ON o.eid=m.eid
           WHERE m.sport=? AND o.bt=? AND o.scope=?"""
    args = [sport, bt, sc]
    if date_from:
        q += " AND m.ts>=?"; args.append(int(dt.datetime.combine(date_from, dt.time()).timestamp()))
    if date_to:
        q += " AND m.ts<?"; args.append(int(dt.datetime.combine(date_to + dt.timedelta(days=1), dt.time()).timestamp()))
    by = {}
    for r in con.execute(q, args):
        e = by.setdefault(r["eid"], (dict(r), {}))
        e[1][r["line"]] = {"close": json.loads(r["close"]), "open": json.loads(r["open"] or "{}")}
    out = list(by.values())
    if leagues:
        ls = [l.lower() for l in leagues]
        out = [x for x in out if any(l in f"{x[0]['league_url']} {x[0]['league']} {x[0]['country']}".lower() for l in ls)]
    out.sort(key=lambda x: x[0]["ts"])
    return out


def consensus(books, n, total=1.0):
    """books {bk: [o1..on]} -> (avg odds list, max odds list, fair probs from avg, n_books)."""
    full = [v for v in books.values() if len(v) == n and all(x and x > 1 for x in v)]
    if not full:
        return None
    avg = [sum(v[i] for v in full) / len(full) for i in range(n)]
    mx = [max(v[i] for v in full) for i in range(n)]
    return avg, mx, fair_probs(avg, total), len(full)


SEASON_RE = re.compile(r" \d{4}(/\d{4})?$")  # "Premier League 2025/2026" -> "Premier League"
SHARP = ["18", "575", "44"]  # Pinnacle (if ever served), BetInAsia (Asian sharp broker), Betfair Exchange


def sharp_fair(books, n, total=1.0):
    """De-vigged probabilities from the first sharp book with a full price set, else None."""
    for bk in SHARP:
        v = books.get(bk)
        if v and len(v) == n and all(x and x > 1 for x in v):
            return fair_probs(v, total), bk
    return None


def pick_line(lines, n, want, timing):
    """want: number, 'main' (most balanced line among well-covered lines) or None (line-less market)."""
    if want is None:
        return 0.0 if 0.0 in lines else (next(iter(lines)) if len(lines) == 1 else None)
    if want != "main":
        w = float(want)
        return w if w in lines else None
    best, best_key = None, None
    maxb = max((len(d[timing] or d["close"]) for d in lines.values()), default=0)
    for ln, d in lines.items():
        c = consensus(d[timing] or {}, n)
        if not c or c[3] < max(2, 0.6 * maxb):
            continue
        key = abs(c[0][0] - c[0][1])
        if best_key is None or key < best_key:
            best, best_key = ln, key
    return best


# ------------------------------------------------------------------ strategy
DEFAULTS = dict(name=None, sport="football", market="OU_FT", sel="over", line=None, price="avg", timing="close",
                min_prob=0.0, max_prob=1.0, min_odds=1.01, max_odds=1000.0, min_books=3, min_edge=None,
                move_min=None, move_max=None, fair="avg", leagues=None, exclude=None, date_from=None, date_to=None)


def run_strategy(con, st, cache=None):
    s = {**DEFAULTS, **st}
    sport, market = s["sport"], s["market"]
    if market not in MARKETS[sport]:
        raise SystemExit(f"unknown market {market} for {sport}; choose from {list(MARKETS[sport])}")
    bt, scope, outcomes, has_line = MARKETS[sport][market]
    line_want = s["line"] if has_line else None
    if has_line and line_want is None:
        line_want = "main"
    key = (sport, market, s["date_from"], s["date_to"], tuple(s["leagues"] or ()))
    if cache is not None and key in cache:
        data = cache[key]
    else:
        df = dt.date.fromisoformat(s["date_from"]) if s["date_from"] else None
        dto = dt.date.fromisoformat(s["date_to"]) if s["date_to"] else None
        data = load(con, sport, market, df, dto, s["leagues"])
        if cache is not None:
            cache[key] = data
    excl = [x.lower() for x in (s["exclude"] or [])]
    n = len(outcomes)
    tot = fair_total(market)
    timing = s["timing"]
    bets = []
    skipped = defaultdict(int)
    for m, lines in data:
        if excl and any(x in f"{m['league_url']} {m['league']} {m['country']}".lower() for x in excl):
            continue
        ln = pick_line(lines, n, line_want, timing)
        if ln is None:
            skipped["line not offered"] += 1; continue
        d = lines[ln]
        books = d[timing]
        c = consensus(books, n, tot)
        if not c:
            skipped["no prices at " + timing] += 1; continue
        avg, mx, fair, nb = c
        if nb < s["min_books"]:
            skipped["too few books"] += 1; continue
        cc = consensus(d["close"], n, tot)
        co = consensus(d["open"], n, tot) if d["open"] else None
        fair_src = "avg"
        if s["fair"] == "sharp":  # judge against a sharp book instead of the soft-book average
            sf = sharp_fair(books, n, tot)
            if not sf:
                skipped["no sharp price"] += 1; continue
            fair, fair_src = sf
            scf = sharp_fair(d["close"], n, tot)
            sof = sharp_fair(d["open"], n, tot) if d["open"] else None
            cc = (cc[0], cc[1], scf[0], cc[3]) if (cc and scf) else None
            co = (co[0], co[1], sof[0], co[3]) if (co and sof) else None
        score = scope_score(sport, m, scope)
        if score is None:
            skipped["no score for scope"] += 1; continue
        sel = s["sel"]
        if sel == "fav":
            idxs = [max(range(n), key=lambda i: fair[i])]
        elif sel == "dog":
            idxs = [min(range(n), key=lambda i: fair[i])]
        elif sel == "all":
            idxs = list(range(n))
        else:
            if sel not in outcomes:
                raise SystemExit(f"selection '{sel}' not in {outcomes} (or fav/dog/all)")
            idxs = [outcomes.index(sel)]
        for i in idxs:
            p = fair[i]
            if s["price"] == "avg":
                price = avg[i]
            elif s["price"] == "max":
                price = mx[i]
            elif s["price"].startswith("bk:"):
                b = books.get(s["price"][3:])
                if not b or len(b) != n:
                    skipped["bookie has no price"] += 1; continue
                price = b[i]
            else:
                raise SystemExit("price must be avg | max | bk:<id>")
            if not (s["min_prob"] <= p <= s["max_prob"]):
                continue
            if not (s["min_odds"] <= price <= s["max_odds"]):
                continue
            edge = price * p - 1  # expected value vs consensus fair prob
            if s["min_edge"] is not None and edge < s["min_edge"]:
                continue
            move = None
            if co and cc:
                move = cc[2][i] - co[2][i]  # + = market moved toward this outcome
            if s["move_min"] is not None or s["move_max"] is not None:
                if timing == "open":
                    raise SystemExit("move filters need timing=close (the move is not known at the open)")
                if move is None:
                    skipped["no opening prices"] += 1; continue
                if s["move_min"] is not None and move < s["move_min"]:
                    continue
                if s["move_max"] is not None and move > s["move_max"]:
                    continue
            profit, res = settle(sport, market, outcomes[i], ln, score, price)
            clv = (price * cc[2][i] - 1) if cc else None  # value vs closing fair price
            bets.append(dict(ts=m["ts"], date=dt.datetime.fromtimestamp(m["ts"]).strftime("%Y-%m-%d"),
                             league=f"{m['country']}: {SEASON_RE.sub('', m['league'] or '')}", home=m["home"], away=m["away"],
                             market=market, sel=outcomes[i], line=ln, odds=round(price, 3), p=round(p, 4),
                             edge=round(edge, 4), clv=None if clv is None else round(clv, 4),
                             move=None if move is None else round(move, 4), books=nb, fair_src=fair_src,
                             score=f"{score[0]}:{score[1]}", res=res, profit=round(profit, 4)))
    return s, bets, dict(skipped)


# ------------------------------------------------------------------ stats
def summarize(bets):
    n = len(bets)
    if n == 0:
        return dict(n=0)
    graded = [b for b in bets if b["res"] != "P"]
    # quarter-line half results count as 3/4 or 1/4 of a win; pushes are left out of the hit rate
    wins = sum({"W": 1, "HW": 0.75, "HL": 0.25, "L": 0}[b["res"]] for b in graded)
    exp = sum(b["p"] for b in graded)
    var = sum(b["p"] * (1 - b["p"]) for b in graded) or 1e-9
    prof = [b["profit"] for b in bets]
    mean = sum(prof) / n
    sd = math.sqrt(sum((x - mean) ** 2 for x in prof) / max(1, n - 1))
    clvs = [b["clv"] for b in bets if b["clv"] is not None]
    return dict(n=n, hit=wins / max(1, len(graded)), exp=exp / max(1, len(graded)),
                z=(wins - exp) / math.sqrt(var), profit=sum(prof), roi=mean,
                t=mean / (sd / math.sqrt(n)) if sd > 0 else 0.0,
                odds=sum(b["odds"] for b in bets) / n,
                clv=sum(clvs) / len(clvs) if clvs else None)


def halves(bets):
    if len(bets) < 2:
        return summarize(bets), dict(n=0)
    k = len(bets) // 2
    return summarize(bets[:k]), summarize(bets[k:])


def fmt(sm):
    if not sm or sm.get("n", 0) == 0:
        return "n=0"
    clv = f"  CLV {sm['clv']*100:+.1f}%" if sm.get("clv") is not None else ""
    return (f"n={sm['n']:<5} won {sm['hit']*100:5.1f}% vs exp {sm['exp']*100:5.1f}% (z {sm['z']:+.2f})  "
            f"avg odds {sm['odds']:.2f}  profit {sm['profit']:+.1f}u  ROI {sm['roi']*100:+.1f}% (t {sm['t']:+.2f}){clv}")


def acca(bets, legs):
    """Group bets per day in kickoff order into tickets of `legs` legs; leftover legs dropped."""
    by_day = defaultdict(list)
    for b in bets:
        by_day[b["date"]].append(b)
    tickets = []
    for day in sorted(by_day):
        lst = sorted(by_day[day], key=lambda b: b["ts"])
        for j in range(0, len(lst) - legs + 1, legs):
            grp = lst[j:j + legs]
            ret = 1.0
            for b in grp:
                ret *= (1 + b["profit"])  # win -> odds, loss -> 0, push -> 1, half results in between
            tickets.append(dict(date=day, ret=ret, odds=math.prod(b["odds"] for b in grp),
                                exp=math.prod(b["p"] for b in grp)))
    if not tickets:
        return "no tickets"
    n = len(tickets)
    won = sum(1 for t in tickets if t["ret"] > 1)
    prof = sum(t["ret"] - 1 for t in tickets)
    return (f"{legs}-leg tickets: {n}  won {won} ({won/n*100:.1f}% vs exp {sum(t['exp'] for t in tickets)/n*100:.1f}%)  "
            f"avg ticket odds {sum(t['odds'] for t in tickets)/n:.2f}  profit {prof:+.1f}u  ROI {prof/n*100:+.1f}%")


def by_group(bets, key, min_n):
    g = defaultdict(list)
    for b in bets:
        g[b[key]].append(b)
    rows = [(k, summarize(v)) for k, v in g.items() if len(v) >= min_n]
    rows.sort(key=lambda x: -(x[1]["hit"] - x[1]["exp"]))
    return rows


def report(s, bets, skipped, args):
    name = s["name"] or f"{s['market']} {s['sel']}" + (f" {s['line']}" if s.get("line") is not None else "")
    print(f"\n=== {name}  [{s['sport']}, price={s['price']}, timing={s['timing']}, fair={s['fair']}, "
          f"prob {s['min_prob']:.2f}-{s['max_prob']:.2f}, odds {s['min_odds']}-{s['max_odds']}]")
    if not bets:
        print("  no qualifying bets", ("(skipped: " + json.dumps(skipped) + ")") if skipped else "")
        return
    print(f"  {bets[0]['date']} .. {bets[-1]['date']}")
    print("  ALL     ", fmt(summarize(bets)))
    h1, h2 = halves(bets)
    print("  1st half", fmt(h1))
    print("  2nd half", fmt(h2))
    holds = h1.get("n") and h2.get("n") and h1["hit"] > h1["exp"] and h2["hit"] > h2["exp"]
    print("  verdict:", "beats the bookies' price in BOTH halves" if holds else "does NOT beat the price in both halves",
          "| profitable in both halves" if (h1.get("n") and h2.get("n") and h1["roi"] > 0 and h2["roi"] > 0) else "")
    if s["price"] == "max":
        print("  note: price=max is the best price across all books - not bettable at one account.")
    if args.acca:
        for L in args.acca:
            print("  ", acca(bets, L))
    if args.by_league:
        print("  by league (min %d bets), best vs expectation first:" % args.min_league)
        for k, sm in by_group(bets, "league", args.min_league):
            print(f"    {k[:45]:<45} {fmt(sm)}")
    if skipped:
        print("  skipped:", ", ".join(f"{k} {v}" for k, v in skipped.items()))
    if args.csv:
        import csv
        path = Path(args.csv)
        if len(getattr(args, "_strategies", [1])) > 1:
            path = path.with_name(f"{path.stem}_{(s['name'] or s['market']).replace(' ', '_')}{path.suffix}")
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(bets[0].keys()))
            w.writeheader(); w.writerows(bets)
        print("  bets written to", path)


# ------------------------------------------------------------------ scan
BANDS = [(0.0, 0.40), (0.40, 0.55), (0.55, 0.70), (0.70, 0.80), (0.80, 0.90), (0.90, 1.0)]
SCAN = {
    "football": [("1X2_FT", s, None) for s in ("home", "draw", "away", "fav", "dog")]
                + [("DC_FT", s, None) for s in ("1X", "X2", "12")]
                + [("BTTS_FT", s, None) for s in ("yes", "no")]
                + [("OU_FT", s, l) for l in (0.5, 1.5, 2.5, 3.5, 4.5) for s in ("over", "under")]
                + [("OU_1H", s, l) for l in (0.5, 1.5, 2.5) for s in ("over", "under")]
                + [("OU_2H", s, l) for l in (0.5, 1.5, 2.5) for s in ("over", "under")]
                + [("AH_FT", s, "main") for s in ("fav", "dog", "home", "away")],
    "basketball": [("ML_OT", s, None) for s in ("home", "away", "fav", "dog")]
                  + [(mk, s, "main") for mk in ("OU_OT", "OU_1H", "OU_2H", "OU_Q1") for s in ("over", "under")]
                  + [(mk, s, "main") for mk in ("AH_OT", "AH_1H") for s in ("home", "away", "fav", "dog")],
}


def scan(con, args):
    cache = {}
    rows = []
    for market, sel, line in SCAN[args.sport]:
        for lo, hi in BANDS:
            st = dict(sport=args.sport, market=market, sel=sel, line=line, price=args.price, timing=args.timing,
                      min_prob=lo, max_prob=hi, min_books=args.min_books, fair=args.fair, leagues=args.leagues, exclude=args.exclude,
                      date_from=args.date_from, date_to=args.date_to)
            try:
                s, bets, _ = run_strategy(con, st, cache)
            except SystemExit:
                continue
            if len(bets) < args.min_n:
                continue
            a = summarize(bets); h1, h2 = halves(bets)
            rows.append((market, sel, line, lo, hi, a, h1, h2))
    if not rows:
        print("nothing to scan - collect odds first (collect.py odds ...)"); return
    k = len(rows)
    # Bonferroni: one-sided z needed for 5% family-wise error across k tests
    from statistics import NormalDist
    zcrit = NormalDist().inv_cdf(1 - 0.05 / k)
    rows.sort(key=lambda r: -r[5]["z"])
    print(f"\nSCAN {args.sport}: {k} rule/band combinations with >= {args.min_n} bets, price={args.price}, timing={args.timing}, fair={args.fair}")
    print(f"With {k} tests, |z| must exceed {zcrit:.2f} before a result is unlikely to be luck. 'both' = beat price in both halves.\n")
    print(f"{'market':<8} {'sel':<6} {'line':<5} {'prob band':<10} {'n':>5} {'won%':>6} {'exp%':>6} {'z':>6} {'ROI%':>7} {'CLV%':>6}  {'H1 won/exp':>12} {'H2 won/exp':>12} both")
    for market, sel, line, lo, hi, a, h1, h2 in rows[: args.top]:
        both = "YES" if (h1["n"] and h2["n"] and h1["hit"] > h1["exp"] and h2["hit"] > h2["exp"]) else ""
        flag = " *" if a["z"] > zcrit else ""
        clv = f"{a['clv']*100:+.1f}" if a.get("clv") is not None else "  -"
        print(f"{market:<8} {sel:<6} {str(line if line is not None else ''):<5} {lo:.2f}-{hi:.2f}  {a['n']:>5} {a['hit']*100:6.1f} {a['exp']*100:6.1f} "
              f"{a['z']:+6.2f} {a['roi']*100:+7.1f} {clv:>6}  {h1['hit']*100:5.1f}/{h1['exp']*100:5.1f} {h2['hit']*100:5.1f}/{h2['exp']*100:5.1f} {both}{flag}")
    print("\n* = passes the multiple-testing threshold. Re-test anything interesting on a later date range (--from) before trusting it.")


# ------------------------------------------------------------------ CLI
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("--price", default="avg", help="avg | max | bk:<bookie id>, e.g. bk:417 (1xBet), bk:849 (BetKing)")
        p.add_argument("--timing", default="close", choices=["close", "open"])
        p.add_argument("--fair", default="avg", choices=["avg", "sharp"],
                       help="where 'expected' comes from: avg of all books, or a sharp book (Pinnacle/BetInAsia/Betfair)")
        p.add_argument("--min-books", type=int, default=3)
        p.add_argument("--leagues", nargs="*", help="keep only leagues whose url/name/country contains any of these")
        p.add_argument("--exclude", nargs="*", help="drop leagues containing any of these")
        p.add_argument("--from", dest="date_from"); p.add_argument("--to", dest="date_to")

    def output(p):
        p.add_argument("--acca", type=int, nargs="*", help="simulate N-leg daily tickets, e.g. --acca 3 5")
        p.add_argument("--by-league", action="store_true"); p.add_argument("--min-league", type=int, default=15)
        p.add_argument("--csv")

    p = sub.add_parser("quick"); common(p); output(p)
    p.add_argument("--sport", required=True, choices=MARKETS)
    p.add_argument("--market", required=True); p.add_argument("--sel", required=True)
    p.add_argument("--line", help="number, or 'main' for the most balanced line")
    p.add_argument("--min-prob", type=float, default=0.0); p.add_argument("--max-prob", type=float, default=1.0)
    p.add_argument("--min-odds", type=float, default=1.01); p.add_argument("--max-odds", type=float, default=1000)
    p.add_argument("--min-edge", type=float); p.add_argument("--move-min", type=float); p.add_argument("--move-max", type=float)
    p.add_argument("--name")

    p = sub.add_parser("run"); output(p); p.add_argument("file")
    p.add_argument("--from", dest="date_from"); p.add_argument("--to", dest="date_to")

    p = sub.add_parser("scan"); common(p)
    p.add_argument("--sport", required=True, choices=MARKETS)
    p.add_argument("--min-n", type=int, default=40); p.add_argument("--top", type=int, default=40)

    p = sub.add_parser("bookies")
    a = ap.parse_args()
    con = store.connect()

    if a.cmd == "bookies":
        for r in con.execute("""SELECT b.id, b.name FROM bookies b ORDER BY CAST(b.id AS INTEGER)"""):
            print(r["id"], r["name"])
        return
    if a.cmd == "scan":
        return scan(con, a)
    if a.cmd == "quick":
        line = a.line
        if line not in (None, "main"):
            line = float(line)
        strategies = [dict(name=a.name, sport=a.sport, market=a.market, sel=a.sel, line=line, price=a.price,
                           timing=a.timing, min_prob=a.min_prob, max_prob=a.max_prob, min_odds=a.min_odds,
                           max_odds=a.max_odds, min_books=a.min_books, min_edge=a.min_edge, move_min=a.move_min,
                           move_max=a.move_max, fair=a.fair, leagues=a.leagues, exclude=a.exclude,
                           date_from=a.date_from, date_to=a.date_to)]
    else:
        strategies = json.loads(Path(a.file).read_text())
        if isinstance(strategies, dict):
            strategies = [strategies]
        for st in strategies:
            if a.date_from: st["date_from"] = a.date_from
            if a.date_to: st["date_to"] = a.date_to
    a._strategies = strategies
    cache = {}
    for st in strategies:
        s, bets, skipped = run_strategy(con, st, cache)
        report(s, bets, skipped, a)


if __name__ == "__main__":
    main()
