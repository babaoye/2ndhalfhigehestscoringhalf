"""Collect finished matches + historical odds from OddsPortal into op_backtest.db.

Usage:
  python collect.py league football/england/premier-league --seasons 2      # matches only
  python collect.py preset football_top --seasons 1                        # every league in leagues.json
  python collect.py dates --sport basketball --from 2026-10-01 --to 2026-11-07   # popular leagues by day
  python collect.py odds --sport football --markets OU_FT OU_1H --workers 4      # per-match odds
  python collect.py odds --sport football --refresh          # re-download, merge newly visible bookmakers
  python collect.py status
  python collect.py validate football_top                                   # check league URLs exist

Matches and odds are separate steps: `league`/`preset`/`dates` list finished games with scores (cheap,
50 games per request); `odds` then fetches every market you ask for (1 request per match + 1 per market).
All HTTP responses are cached in cache/http, so re-running never re-downloads.
"""
import argparse, datetime as dt, json, re, sys, urllib.parse
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import op_client as op
import store
from markets import MARKETS, SPORT_ID, DEFAULT_MARKETS, parse_score

HERE = Path(__file__).parent
ARCHIVE_RE = re.compile(r"(/ajax-sport-country-tournament-archive_/[0-9]+/[A-Za-z0-9]+/[X0-9]+/[0-9]+/[0-9]+)")


# ---------------------------------------------------------------- match discovery
def _row_to_match(r, sport, league_url=None, season=None):
    raw = r.get("postmatchResult") or r.get("result") or ""
    ok_stage = (3, None)
    if sport == "hockey":  # keep OT / shootout games: the partial still holds the 3 regulation periods
        raw = re.split(r"&nbsp;|\s", raw)[0]
        ok_stage = (3, 10, 11, 12, None)
    res = parse_score(raw)
    if not res or r.get("event-stage-id") not in ok_stage:
        return None
    txt = (r.get("homeTextInResult") or "") + (r.get("awayTextInResult") or "")
    if txt and not (sport == "hockey" and txt.strip().strip(".").upper() in ("OT", "SO", "PEN", "AP", "AET")):  # awarded / walkover
        return None
    bc = r.get("breadcrumbs") or {}
    return {
        "eid": r["encodeEventId"], "sport": sport, "country": r.get("country-name"),
        "league": r.get("tournament-name"),
        "league_url": league_url or (bc.get("tournament") or {}).get("url"),
        "season": season, "ts": r.get("date-start-timestamp"),
        "home": r.get("home-name"), "away": r.get("away-name"),
        "ft_h": res[0], "ft_a": res[1], "partial": r.get("partialresult"),
    }


def _archive_quick_odds(r, sport):
    """The archive rows already carry each bookie's closing 1X2 / moneyline price (no opening)."""
    out = {}
    for o in r.get("odds") or []:
        pwp = o.get("positionsWithProviders") or {}
        if isinstance(pwp, list):
            pwp = {str(i): v for i, v in enumerate(pwp)}
        if not pwp or not all(isinstance(v, dict) for v in pwp.values()):
            continue
        npos = len(pwp)
        books = {}
        for pos in range(npos):
            for bk, v in (pwp.get(str(pos)) or {}).items():
                if not isinstance(v, dict):
                    continue
                od = v.get("odds")
                val = od[0] if isinstance(od, list) and od else (next(iter(od.values())) if isinstance(od, dict) and od else None)
                if val:
                    books.setdefault(bk, [None] * npos)[pos] = float(val)
        books = {b: v for b, v in books.items() if all(v)}
        if books:
            out[(o["bettingTypeId"], o["scopeId"])] = books
        break
    return out


def season_pages(league_path, n_seasons):
    """league_path like 'football/england/premier-league' -> list of results-page paths, newest first."""
    league_path = league_path.strip("/")
    base = f"/{league_path}/results/"
    html = op.get_html(base)
    pat = re.compile(r"/" + re.escape(league_path) + r"-(\d{4})(?:-(\d{4}))?/results/")
    past = sorted({(int(m.group(2) or m.group(1)), m.group(0)) for m in pat.finditer(html)}, reverse=True)
    return [(base, html)] + [(p, None) for _, p in past[: max(0, n_seasons - 1)]]


def collect_league(con, league_path, sport, n_seasons=1, verbose=True):
    total = 0
    for page_path, html in season_pages(league_path, n_seasons):
        html = html or op.get_html(page_path)
        m = ARCHIVE_RE.search(html)
        if not m:
            print(f"  ! no archive endpoint on {page_path}")
            continue
        sm = re.search(r'activeSeason\\?":\{\\?"id\\?":\d+,\\?"name\\?":\\?"([^"\\]+)', html)
        season = sm.group(1) if sm else page_path
        url = m.group(1) + "/"
        page, n = 1, 0
        while True:
            path = url if page == 1 else f"{url}page/{page}/"
            # current-season pages change daily -> don't cache them
            d = op.fetch(path, cache=(page_path != f"/{league_path.strip('/')}/results/")).get("d", {})
            rows = d.get("rows") or []
            if isinstance(rows, dict):  # some archive pages send rows keyed by index instead of a list
                rows = list(rows.values())
            for r in rows:
                if not isinstance(r, dict):
                    continue
                mt = _row_to_match(r, sport, f"/{league_path.strip('/')}/", season)
                if mt:
                    store.upsert_match(con, mt)
                    for (bt, sc), books in _archive_quick_odds(r, sport).items():
                        con.execute("INSERT OR IGNORE INTO odds(eid,bt,scope,line,close,open,n_books) VALUES(?,?,?,?,?,?,?)",
                                    (mt["eid"], bt, sc, 0.0, json.dumps(books), "{}", len(books)))
                    n += 1
            pg = d.get("pagination") or {}
            if not rows or page >= (pg.get("pageCount") or 1):
                break
            page += 1
        con.commit()
        total += n
        if verbose:
            print(f"  {league_path} [{season}] {n} finished matches")
    return total


def collect_dates(con, sport, d_from, d_to):
    sid = SPORT_ID[sport]
    day = d_from
    total = 0
    while day <= d_to:
        ds = day.strftime("%Y%m%d")
        cache = day < dt.date.today() - dt.timedelta(days=1)
        d = op.fetch(f"/ajax-nextgames-popular-leagues/{sid}/1/{ds}", cache=cache).get("d", {})
        n = 0
        for r in d.get("rows") or []:
            mt = _row_to_match(r, sport)
            if mt:
                store.upsert_match(con, mt)
                n += 1
        con.commit()
        print(f"  {day} {n} finished {sport} matches")
        total += n
        day += dt.timedelta(days=1)
    return total


# ---------------------------------------------------------------- odds
def _parse_back(back, outcomes):
    """oddsdata.back -> {line: {"close": {bk:[..]}, "open": {bk:[..]}}}"""
    lines = {}
    n = len(outcomes)

    def norm(v):
        if isinstance(v, dict):
            v = [v.get(str(i)) for i in range(n)]
        if not isinstance(v, list) or len(v) < n:
            return None
        try:
            v = [float(x) for x in v[:n]]
        except (TypeError, ValueError):
            return None
        return v if all(x > 1.0 for x in v) else None

    for item in back.values():
        if item.get("handicapTypeId") not in (0, None) or item.get("mixedParameterId") not in (0, None):
            continue
        try:
            line = float(item.get("handicapValue") or 0)
        except ValueError:
            continue
        act = item.get("act") or {}
        close, opn = {}, {}
        for bk, v in (item.get("odds") or {}).items():
            if act and act.get(bk) is False:
                continue
            c = norm(v)
            if c:
                close[bk] = c
                o = norm((item.get("openingOdd") or {}).get(bk))
                if o:
                    opn[bk] = o
        if close:
            lines[line] = {"close": close, "open": opn}
    return lines


def fetch_match_odds(eid, sport, market_keys, refresh=False):
    sh = op.fetch(f"/ajax-event-data-shell/{eid}/0").get("d", {})
    ed = sh.get("eventData") or {}
    if not ed.get("xhashf"):
        return eid, {}, "no shell"
    xhf = urllib.parse.unquote(ed["xhashf"])
    ver = ed.get("versionId", 1)
    sid = SPORT_ID[sport]
    out = {}
    for mk in market_keys:
        bt, sc, outcomes, _ = MARKETS[sport][mk]
        try:
            d = op.fetch(f"/proxy/match-event/{ver}-{sid}-{eid}-{bt}-{sc}-{xhf}.dat?geo=NG&lang=en", cache=not refresh).get("d", {})
        except Exception as e:
            out[(bt, sc)] = None
            continue
        back = (d.get("oddsdata") or {}).get("back") or {}
        out[(bt, sc)] = _parse_back(back, outcomes) if isinstance(back, dict) else {}
    return eid, out, None


def collect_odds(con, sport, market_keys, limit=None, workers=4, leagues=None, since=None, refresh=False):
    wanted = [(MARKETS[sport][k][0], MARKETS[sport][k][1]) for k in market_keys]
    q = "SELECT eid FROM matches WHERE sport=?"
    args = [sport]
    if since:
        q += " AND ts>=?"
        args.append(int(dt.datetime.combine(since, dt.time()).timestamp()))
    if leagues:
        q += " AND (" + " OR ".join("league_url LIKE ?" for _ in leagues) + ")"
        args += [f"%{l.strip('/')}%" for l in leagues]
    q += " ORDER BY ts DESC"
    eids = [r["eid"] for r in con.execute(q, args)]
    done = {}
    for r in con.execute("SELECT eid, bt, scope FROM fetched"):
        done.setdefault(r["eid"], set()).add((r["bt"], r["scope"]))
    todo = []
    for e in eids:
        miss = list(market_keys) if refresh else [k for k, w in zip(market_keys, wanted) if w not in done.get(e, set())]
        if miss:
            todo.append((e, miss))
    if limit:
        todo = todo[:limit]
    print(f"odds: {len(todo)} matches need markets ({len(eids)} {sport} matches in scope)")
    ok = fail = 0
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(fetch_match_odds, e, sport, miss, refresh) for e, miss in todo]
        for i, f in enumerate(as_completed(futs), 1):
            try:
                eid, mk, err = f.result()
            except Exception as e:
                fail += 1
                if fail <= 5 or fail % 100 == 0:
                    print(f"  fail #{fail}: {str(e)[:200]}")
                continue
            if err:
                fail += 1
                if fail <= 5 or fail % 100 == 0:
                    print(f"  fail #{fail}: {eid} {err}")
                continue
            for (bt, sc), lines in mk.items():
                if lines is None:
                    continue
                store.save_market(con, eid, bt, sc, lines)
            ok += 1
            if i % 25 == 0:
                con.commit()
                print(f"  {i}/{len(todo)} done ({fail} failed)")
    con.commit()
    print(f"odds: {ok} matches saved, {fail} failed")


def load_bookies(con):
    try:
        d = op.fetch("/ajax-providers-bonus-data/0/?logged=0").get("d", {})
        for k, v in (d.get("providersNames") or {}).items():
            con.execute("INSERT OR REPLACE INTO bookies(id,name) VALUES(?,?)", (str(k), v))
        con.commit()
    except Exception as e:
        print("bookie names unavailable:", e)


def status(con):
    print("matches by sport / league:")
    for r in con.execute("""SELECT sport, league_url, COUNT(*) n, MIN(ts) a, MAX(ts) b,
                            SUM(EXISTS(SELECT 1 FROM fetched f WHERE f.eid=m.eid)) wo
                            FROM matches m GROUP BY sport, league_url ORDER BY sport, n DESC"""):
        a = dt.datetime.fromtimestamp(r["a"]).date() if r["a"] else "?"
        b = dt.datetime.fromtimestamp(r["b"]).date() if r["b"] else "?"
        print(f"  {r['sport']:<10} {str(r['league_url']):<50} {r['n']:>6} games  {a} .. {b}  with odds: {r['wo']}")
    print("odds rows by market:")
    for r in con.execute("SELECT bt, scope, COUNT(DISTINCT eid) n FROM odds GROUP BY bt, scope ORDER BY n DESC"):
        names = [f"{s}:{k}" for s, mk in MARKETS.items() for k, v in mk.items() if (v[0], v[1]) == (r["bt"], r["scope"])]
        print(f"  bt={r['bt']} scope={r['scope']} {'/'.join(names):<35} {r['n']} matches")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("league"); p.add_argument("path"); p.add_argument("--seasons", type=int, default=1)
    p = sub.add_parser("preset"); p.add_argument("name"); p.add_argument("--seasons", type=int, default=1)
    p = sub.add_parser("validate"); p.add_argument("name")
    p = sub.add_parser("dates"); p.add_argument("--sport", required=True, choices=SPORT_ID)
    p.add_argument("--from", dest="d_from", required=True); p.add_argument("--to", dest="d_to", required=True)
    p = sub.add_parser("odds"); p.add_argument("--sport", required=True, choices=SPORT_ID)
    p.add_argument("--markets", nargs="*"); p.add_argument("--limit", type=int)
    p.add_argument("--workers", type=int, default=4); p.add_argument("--leagues", nargs="*")
    p.add_argument("--since", help="only matches on/after YYYY-MM-DD")
    p.add_argument("--refresh", action="store_true",
                   help="re-download odds for matches already done and merge in any new bookmakers")
    sub.add_parser("status")
    a = ap.parse_args()
    con = store.connect()

    if a.cmd == "league":
        sport = a.path.strip("/").split("/")[0]
        collect_league(con, a.path, sport, a.seasons)
    elif a.cmd in ("preset", "validate"):
        presets = json.loads((HERE / "leagues.json").read_text())
        if a.name not in presets:
            sys.exit(f"unknown preset; choose from {list(presets)}")
        for path in presets[a.name]:
            sport = path.split("/")[0]
            try:
                if a.cmd == "validate":
                    html = op.get_html(f"/{path}/results/")
                    print(("OK  " if ARCHIVE_RE.search(html) else "BAD ") + path)
                else:
                    collect_league(con, path, sport, a.seasons)
            except Exception as e:
                print(f"BAD {path}: {e}")
    elif a.cmd == "dates":
        collect_dates(con, a.sport, dt.date.fromisoformat(a.d_from), dt.date.fromisoformat(a.d_to))
    elif a.cmd == "odds":
        load_bookies(con)
        mk = a.markets or DEFAULT_MARKETS[a.sport]
        bad = [m for m in mk if m not in MARKETS[a.sport]]
        if bad:
            sys.exit(f"unknown markets {bad}; choose from {list(MARKETS[a.sport])}")
        collect_odds(con, a.sport, mk, a.limit, a.workers, a.leagues,
                     dt.date.fromisoformat(a.since) if a.since else None, a.refresh)
    elif a.cmd == "status":
        status(con)


if __name__ == "__main__":
    main()
