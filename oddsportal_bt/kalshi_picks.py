"""Live picker: SportyBet legs whose price is good value against Kalshi's live chance (TIER 2 ONLY for now).

Why: kalshi_bt.py (22 Dec 2026, 655k real pre-game prices) showed Kalshi prices are calibrated in every sport and
family (each 0.05 band wins within ~1-2 points of its price). So a Kalshi price is a trustworthy "true chance".
NOT yet proven: the legs this script finds are the ones where SportyBet and Kalshi DISAGREE, and the all-markets
calibration does not show Kalshi is right in those (selection effect seen in basketball). Until the SportyBet price
archive x tracking/kalshi_pre overlap test has enough games, every leg here is capped at TIER 2.

est = calibrated real win rate of the leg's Kalshi band (reports/kalshi_calib.json, worse of all-games and TEST).
A leg is kept when est >= 0.78 (Tier 2), est x SportyBet price >= 1.02 (value gate) and est - 1/price <= 0.15
(a bigger gap almost always means a wrong match or a rule difference, so it is dropped and printed).

Markets mapped ONLY where Kalshi's and SportyBet's settlement rules were checked to be the same (22 Dec 2026):
  basketball (all leagues, incl. overtime both sides): winner 219, total 225, spread 223, team total 227/228
  soccer (90 min + stoppage both sides): 1X2 1 (+ Double Chance 10 for a Kalshi "No"), total 18,
          spread -> Asian Handicap 16 (.5 lines), BTTS 29, team total 19/20
  ice hockey: winner only (Kalshi incl. OT + shootout = SportyBet 406). NOT totals (Kalshi counts a shootout as a
          goal, SportyBet 18 is regulation) and NOT spreads (shootout rule not confirmed).
Kalshi game start = occurrence_datetime - 3 h (verified on NBA, EPL, NHL). Kalshi chance = live bid/ask mid
(spread <= 0.10 only, as in the backtest).

    python kalshi_picks.py            games starting in the next 36 h
    python kalshi_picks.py 48         next 48 h
Output: reports/kalshi_picks_{date}.json (legs in book_batch format, tier 2).
"""
import datetime as dt, difflib, json, re, sys, time, unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from book_favs import sporty_all, http, LAGOS
from espn_bpi_collect import g
from kalshi_bt import family
from kalshi_candles import VIRTUAL

HERE = Path(__file__).parent
B = "https://api.elections.kalshi.com/trade-api/v2"
KDIR = HERE.parent / "tracking" / "kalshi"
CAL = json.load(open(HERE / "reports" / "kalshi_calib.json", encoding="utf-8"))
MIN_EST, MIN_EV, MAX_GAP = 0.78, 1.02, 0.15
SPORT_ID = {"basketball": 2, "football": 1, "hockey": 4}
WANT = {"basketball": ("winner", "total", "spread", "team total"),
        "football": ("winner", "total", "spread", "BTTS", "team total"),
        "hockey": ("winner",)}
ALIAS = {"los angeles c": "clippers", "los angeles l": "lakers", "la clippers": "clippers", "la lakers": "lakers",
         "new york r": "rangers", "new york i": "islanders", "new york": "knicks new york", "brooklyn": "nets brooklyn",
         "golden state": "warriors golden state", "oklahoma city": "thunder oklahoma", "man city": "manchester city",
         "man united": "manchester united", "manchester u": "manchester united", "manchester c": "manchester city"}


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\b(fc|cf|afc|sc|ac|bc|bk|the|of|univ|university)\b", " ", s)
    return re.sub(r"[^a-z0-9 ]+", " ", s).split()


def sim(k, s):
    """Similarity of a Kalshi team name k to a SportyBet team name s (0-1)."""
    k = ALIAS.get((k or "").lower().strip(), k)
    a, b = norm(k), norm(s)
    if not a or not b:
        return 0.0
    if " ".join(a) in " ".join(b) or " ".join(b) in " ".join(a):
        return 1.0
    hit = sum(1 for w in a if any(w == x or (len(w) >= 4 and (x.startswith(w) or w.startswith(x))) for x in b))
    return max(hit / len(a), difflib.SequenceMatcher(None, " ".join(a), " ".join(b)).ratio() * 0.9)


def est_of(fam, p):
    band = f"{min(int(p * 20 + 1e-9) / 20, 0.95):.2f}"
    r = CAL.get(f"{fam}|{band}")
    if not r or r["n"] < 200 or (r.get("n_test") or 0) < 100:
        return None
    return min(r["won"], r["test"])


def ts(s):
    s = s.replace("Z", "+00:00")
    if "." in s:
        h, rest = s.split(".", 1)
        i = len(rest) - len(rest.lstrip("0123456789"))
        s = h + "." + rest[:i].ljust(6, "0")[:6] + rest[i:]
    return dt.datetime.fromisoformat(s)


def open_markets(ser):
    rows, cur = [], ""
    for _ in range(10):
        d = g(f"{B}/markets?series_ticker={ser}&status=open&limit=1000" + (f"&cursor={cur}" if cur else "")) or {}
        rows += d.get("markets") or []
        cur = d.get("cursor") or ""
        if not cur:
            break
    return ser, rows


def teams_from_rules(m):
    t = re.search(r"\bthe (.+?) vs\.? (.+?) (?:men's |women's |professional |Pro |NHL |NBA |EPL )", m.get("rules_primary") or "")
    return (t.group(1).strip(), t.group(2).strip()) if t else None


def kalshi_side(m, fam_kind, teams):
    """Describe the market as (kind, team or None, line) for mapping. team = index 0/1 into teams, or 'tie'."""
    title, sub = m.get("title") or "", m.get("yes_sub_title") or ""
    line = m.get("floor_strike")
    if fam_kind == "winner":
        if re.match(r"tie\b", sub.strip(), re.I):
            return ("winner", "tie", None)
        name = re.sub(r"\s+wins?$", "", title.strip(), flags=re.I) if title.lower().endswith("wins") else sub
        return ("winner", name, None)
    if fam_kind in ("spread", "team total"):
        name = re.split(r"\s+(?:wins by|over)\s", title, 1)[0].strip()
        return (fam_kind, name, line)
    return (fam_kind, None, line)


def map_leg(sport, kind, who, line, yes, home_is, mk_by):
    """-> (marketId, specifier, outcome desc) on SportyBet, or None. home_is: 0 if Kalshi team is home, 1 if away."""
    def find(mid, spec, desc):
        for m in mk_by.get(mid, []):
            if (m.get("specifier") or "") == (spec or ""):
                for o in m["outcomes"]:
                    if o["desc"] == desc and o.get("isActive", 1):
                        return mid, spec or None, o
        return None
    if kind == "winner":
        if sport == "basketball":
            return find("219", "", ("Home" if home_is == 0 else "Away") if yes else ("Away" if home_is == 0 else "Home"))
        if sport == "hockey":
            return find("406", "", ("Home" if home_is == 0 else "Away") if yes else ("Away" if home_is == 0 else "Home"))
        if who == "tie":
            return find("1", "", "Draw") if yes else find("10", "", "Home or Away")
        return find("1", "", "Home" if home_is == 0 else "Away") if yes else \
            find("10", "", "Draw or Away" if home_is == 0 else "Home or Draw")
    if line is None or abs(line * 2 - round(line * 2)) > 1e-9 or abs(line - int(line)) < 1e-9:
        return None  # only x.5 lines map exactly
    L = f"{line:g}"
    if kind == "total":
        mid = "225" if sport == "basketball" else "18"
        return find(mid, f"total={L}", f"{'Over' if yes else 'Under'} {L}")
    if kind == "team total":
        mid = ("227" if home_is == 0 else "228") if sport == "basketball" else ("19" if home_is == 0 else "20")
        return find(mid, f"total={L}", f"{'Over' if yes else 'Under'} {L}")
    if kind == "spread":  # Kalshi: team wins by over L  ==  team -L
        mid = "223" if sport == "basketball" else "16"
        spec = f"hcp={-line:g}" if home_is == 0 else f"hcp={line:g}"
        if home_is == 0:
            desc = f"Home (-{L})" if yes else f"Away (+{L})"
        else:
            desc = f"Away (-{L})" if yes else f"Home (+{L})"
        return find(mid, spec, desc)
    if kind == "BTTS":
        return find("29", "", "Yes" if yes else "No")
    return None


def main():
    hours = float(sys.argv[1]) if len(sys.argv) > 1 else 36
    now = dt.datetime.now(dt.timezone.utc)
    end = now + dt.timedelta(hours=hours)
    sers = []
    for f in sorted(KDIR.glob("KX*.jsonl")):
        fam = family(f.stem)
        sport, kind = fam.split(" | ")
        if f.stem.startswith(tuple("KX" + v for v in VIRTUAL)):
            continue
        if sport in WANT and kind in WANT[sport] and not re.search(r"[1-4]Q|[1-3]P|1H|2H", f.stem[2:]):
            sers.append((f.stem, sport, kind, fam))
    print(f"{len(sers)} Kalshi series to read (open markets)", flush=True)
    meta = {s: (sp, k, fm) for s, sp, k, fm in sers}
    with ThreadPoolExecutor(6) as ex:
        got = list(ex.map(open_markets, [s for s, *_ in sers]))
    events = {}  # (sport, league-free game key) -> data
    nk = 0
    for ser, rows in got:
        sport, kind, fam = meta[ser]
        for m in rows:
            occ = m.get("occurrence_datetime")
            if not occ:
                continue
            start = ts(occ) - dt.timedelta(hours=3)
            if not (now + dt.timedelta(minutes=30) <= start <= end):
                continue
            b, a = float(m.get("yes_bid_dollars") or 0), float(m.get("yes_ask_dollars") or 0)
            if not (0 < b < a < 1 and a - b <= 0.10):
                continue
            nk += 1
            key = (sport, m["event_ticker"].split("-", 1)[1])
            ev = events.setdefault(key, {"sport": sport, "start": start, "teams": None, "mk": [], "series": set()})
            ev["teams"] = ev["teams"] or teams_from_rules(m)
            ev["series"].add(ser)
            ev["mk"].append((kind, fam, m, (a + b) / 2))
    print(f"{nk} live Kalshi markets with a tight price in {len(events)} games starting in the next {hours:g} h", flush=True)
    sb = {}
    for sport, sid in SPORT_ID.items():
        if any(e["sport"] == sport for e in events.values()):
            mk0 = {"basketball": "219", "football": "1", "hockey": "406"}[sport]
            sb[sport] = [e for e in sporty_all(sid, mk0) if now.timestamp() * 1000 + 30 * 60e3 <= e["estimateStartTime"]]
            print(f"  SportyBet {sport}: {len(sb[sport])} upcoming games", flush=True)
    legs, unmatched, dropped, used = [], [], [], set()
    n_match, checked = 0, []
    for key, ev in sorted(events.items(), key=lambda kv: kv[1]["start"]):
        if not ev["teams"]:
            unmatched.append((key, "no team names"))
            continue
        k1, k2 = ev["teams"]
        st = ev["start"].timestamp() * 1000
        best = None
        for e in sb.get(ev["sport"], []):
            if abs(e["estimateStartTime"] - st) > 90 * 60e3:
                continue
            s_a = min(sim(k1, e["homeTeamName"]), sim(k2, e["awayTeamName"]))
            s_b = min(sim(k1, e["awayTeamName"]), sim(k2, e["homeTeamName"]))
            sc, flip = (s_a, False) if s_a >= s_b else (s_b, True)
            if best is None or sc > best[0]:
                best = (sc, flip, e)
        if not best or best[0] < 0.6:
            unmatched.append((key, f"{k1} v {k2}"))
            continue
        _, flip, e = best
        n_match += 1
        if e["eventId"] in used:
            continue
        try:
            d = http(f"https://www.sportybet.com/api/ng/factsCenter/event?eventId={e['eventId']}&productId=3").get("data") or {}
        except Exception:
            continue
        mk_by = {}
        for m in d.get("markets") or []:
            mk_by.setdefault(str(m["id"]), []).append(m)
        game = f"{e['homeTeamName']} v {e['awayTeamName']}"
        cands = []
        for kind, fam, m, p in ev["mk"]:
            kind2, who, line = kalshi_side(m, kind, ev["teams"])
            if who and who != "tie":
                sh, sa = sim(who, e["homeTeamName"]), sim(who, e["awayTeamName"])
                if max(sh, sa) < 0.6 or abs(sh - sa) < 0.15:
                    continue
                home_is = 0 if sh > sa else 1
            else:
                home_is = None
            for yes, chance in ((True, p), (False, 1 - p)):
                est = est_of(fam, chance)
                if est is None or est < MIN_EST:
                    continue
                r = map_leg(ev["sport"], kind2, who, line, yes, home_is, mk_by)
                if not r:
                    continue
                mid, spec, o = r
                price = float(o["odds"])
                if price <= 1.0:
                    continue
                val, gap = est * price, est - 1 / price
                leg = {"sport": ev["sport"], "game": game, "tour": e["_tour"], "eventId": e["eventId"], "marketId": mid,
                       "specifier": spec, "outcomeId": o["id"], "pick": f"{(d.get('markets') and next((x['desc'] for x in mk_by[mid]), mid))} {o['desc']}",
                       "kalshi": m["ticker"] + (" YES" if yes else " NO"), "kalshi_chance": round(chance, 3), "est": round(est, 3),
                       "price": price, "now": price, "value": round(val, 3), "gap": round(gap, 3), "tier": 2,
                       "start": dt.datetime.fromtimestamp(e["estimateStartTime"] / 1000, LAGOS).strftime("%d %b %H:%M"), "family": fam}
                checked.append(val)
                if val < MIN_EV:
                    continue
                if gap > MAX_GAP:
                    dropped.append(leg)
                    continue
                cands.append(leg)
        if cands:
            used.add(e["eventId"])
            legs.append(max(cands, key=lambda r: (r["est"] >= 0.82, r["value"])))  # one leg per game
        time.sleep(0.3)
    legs.sort(key=lambda r: -r["est"])
    checked.sort(reverse=True)
    print(f"\nKalshi games matched to SportyBet: {n_match}; SportyBet legs with est >= {MIN_EST}: {len(checked)}; best values: "
          + ", ".join(f"{v:.3f}" for v in checked[:8]))
    print(f"matched games with a value leg: {len(legs)}   unmatched Kalshi games: {len(unmatched)}")
    for r in legs:
        print(f"  T2 {r['sport'][:4]} {r['start']} {r['game'][:44]:44} {r['pick'][:38]:38} @{r['price']:.2f}"
              f"  Kalshi {r['kalshi_chance']:.2f} -> est {r['est']:.3f}  value {r['value']:.3f}")
    if dropped:
        print(f"\n{len(dropped)} legs DROPPED (gap > {MAX_GAP:.0%}: likely wrong match or rule difference):")
        for r in dropped[:15]:
            print(f"  {r['game'][:40]:40} {r['pick'][:34]:34} @{r['price']:.2f} est {r['est']:.3f} [{r['kalshi']}]")
    if unmatched:
        print("\nunmatched (first 25):", "; ".join(f"{k[0][:4]} {t}" for k, t in unmatched[:25]))
    out = HERE / "reports" / f"kalshi_picks_{dt.datetime.now(LAGOS):%Y-%m-%d}.json"
    out.write_text(json.dumps(legs, indent=1), encoding="utf-8")
    print(f"\nsaved {out.name} ({len(legs)} legs, all TIER 2: Kalshi-vs-SportyBet disagreement not yet backtested)")


if __name__ == "__main__":
    main()
