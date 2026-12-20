"""Find the favourite-rule picks on SportyBet, check the price, vet each game with API-Football,
and generate SportyBet booking codes (no money is placed - the user stakes the code themselves).

  python book_favs.py            # dry run: match + price check + vetting, no codes
  python book_favs.py --book     # also create the booking codes and log legs to tracking/picks_log.csv
"""
import argparse, json, os, re, ssl, sys, time, unicodedata, urllib.parse, urllib.request
from datetime import datetime, timezone, timedelta
from difflib import SequenceMatcher
from pathlib import Path

import certifi

ROOT = Path(__file__).resolve().parent.parent
CTX = ssl.create_default_context(cafile=certifi.where())
SH = {"Accept": "application/json, text/plain, */*", "Content-Type": "application/json",
      "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
      "Referer": "https://www.sportybet.com/ng/", "Origin": "https://www.sportybet.com"}
LAGOS = timezone(timedelta(hours=1))

# (kick-off Lagos, competition, home, away, side to back, sharp chance) from reports/predictions_2026-11-09.md
PICKS = [  # (kick-off Lagos, competition, home, away, side, SHARP chance) - reports/predictions_2026-11-17.md
    ("2026-11-19 00:30", "Brazil Serie A", "Flamengo", "Athletico-PR", "home", 0.77),
    ("2026-11-20 20:00", "Eerste Divisie", "Heracles", "Jong PSV", "home", 0.83),
    ("2026-11-20 20:30", "Bundesliga", "Bayern Munich", "Koln", "home", 0.89),
    ("2026-11-21 14:00", "Super Lig", "Galatasaray", "Samsunspor", "home", 0.77),
    ("2026-11-21 15:00", "Serie A", "Como", "Cagliari", "home", 0.73),
    ("2026-11-21 15:30", "Bundesliga", "Bayer Leverkusen", "Paderborn", "home", 0.76),
    ("2026-11-21 16:00", "Scottish Premiership", "Celtic", "St. Mirren", "home", 0.81),
    ("2026-11-21 16:00", "Championship", "Wolves", "Charlton", "home", 0.72),
    ("2026-11-21 16:00", "Championship", "West Ham", "Preston", "home", 0.79),
    ("2026-11-21 17:00", "Austrian Bundesliga", "LASK", "Hartberg", "home", 0.74),
    ("2026-11-21 18:00", "Serie A", "Parma", "AS Roma", "away", 0.74),
    ("2026-11-21 21:00", "LaLiga", "Real Madrid", "Celta Vigo", "home", 0.82),
    ("2026-11-22 12:30", "Serie A", "Juventus", "Venezia", "home", 0.71),
    ("2026-11-22 14:00", "LaLiga", "Barcelona", "Villarreal", "home", 0.81),
    ("2026-11-22 15:00", "Ligue 1", "Paris FC", "Angers", "home", 0.71),
    ("2026-11-22 17:00", "Super Lig", "Trabzonspor", "Eyupspor", "home", 0.83),
    # re-check 2026-11-21 (reports/predictions_2026-11-21.md): only these still qualify on the sharp price
    ("2026-11-21 18:00", "Swiss Super League", "Lugano", "Grasshoppers", "home", 0.72),
    ("2026-11-21 18:00", "Swiss Super League", "Young Boys", "Thun", "home", 0.71),
    # 10:04 re-run with BetInAsia back (sharp on 168/176 games)
    ("2026-11-21 13:30", "Premier League", "Manchester City", "Fulham", "home", 0.71),
    ("2026-11-21 13:30", "Championship", "Southampton", "Derby", "home", 0.71),
    ("2026-11-21 13:30", "League One", "Reading", "Bromley", "home", 0.70),
    ("2026-11-21 18:15", "Jupiler Pro League", "Genk", "RAAL La Louviere", "home", 0.70),
    ("2026-11-21 20:45", "Jupiler Pro League", "KV Mechelen", "Club Brugge KV", "away", 0.71),
    # 25-29 Nov from reports/predictions_2026-11-24.md (not already in GP5YVA, no Eredivisie)
    ("2026-11-25 18:45", "Champions League", "Sabah FC", "Barcelona", "away", 0.90),
    ("2026-11-25 21:00", "Champions League", "Atl. Madrid", "Viking", "home", 0.88),
    ("2026-11-26 18:45", "Europa League", "Royale Union SG", "Lech Poznan", "home", 0.70),
    ("2026-11-26 21:00", "Europa League", "Ferencvaros", "Celje", "home", 0.71),
    ("2026-11-26 21:00", "Europa League", "Hoffenheim", "Sturm Graz", "home", 0.72),
    ("2026-11-26 21:00", "Europa League", "Sunderland", "Jagiellonia", "home", 0.78),
    ("2026-11-26 21:00", "Europa League", "Juventus", "Omonia", "home", 0.82),
    ("2026-11-26 21:00", "Europa League", "Lyon", "Lillestrom", "home", 0.82),
    ("2026-11-28 15:30", "Bundesliga", "Hamburger SV", "Bayern Munich", "away", 0.79),
    ("2026-11-28 20:45", "Serie A", "Inter", "Genoa", "home", 0.74),
    ("2026-11-28 20:45", "Ligue 1", "PSG", "Lorient", "home", 0.80),
    ("2026-11-29 17:00", "Super Lig", "Fenerbahce", "Erzurumspor", "home", 0.76),
    # reports/predictions_2026-11-27.md (to 6 Dec); cup ties with extra time (DFB-Pokal, FA Cup) left out
    ("2026-11-27 20:00", "Eredivisie", "Groningen", "Willem II", "home", 0.77),
    ("2026-11-28 18:45", "Eredivisie", "PSV", "Go Ahead Eagles", "home", 0.78),
    ("2026-11-28 19:30", "Austrian Bundesliga", "Austria Lustenau", "Rapid Vienna", "away", 0.72),
    ("2026-11-30 21:15", "Liga Portugal", "Benfica", "Famalicao", "home", 0.82),
    ("2026-12-05 20:45", "Serie A", "Napoli", "Lecce", "home", 0.73),
    # dropped 2026-12-03: ("2026-12-05 20:45", "Ligue 1", "Monaco", "Angers", "home", 0.74),
    # dropped 2026-12-03: ("2026-12-06 18:00", "Serie A", "Juventus", "Udinese", "home", 0.71),
    ("2026-12-06 20:45", "Serie A", "AC Milan", "Parma", "home", 0.77),
    # reports/predictions_2026-12-03.md; dropped: cup ties (Copa del Rey, Coppa Italia, FA Cup), Galatasaray (on HANCNV);
    # leagues weak in backtest + forward (Eredivisie, Bundesliga, Ligue 1, Belgium) excluded from now on
    ("2026-12-05 13:30", "Championship", "Middlesbrough", "Derby", "home", 0.78),
    ("2026-12-05 16:00", "Scottish Premiership", "Celtic", "St Johnstone", "home", 0.80),
    ("2026-12-06 14:00", "Super Lig", "Besiktas", "Samsunspor", "home", 0.77),
    ("2026-12-06 14:00", "Superliga", "Midtjylland", "Silkeborg", "home", 0.72),
    ("2026-12-06 16:30", "Swiss Super League", "St. Gallen", "Grasshoppers", "home", 0.71),
]


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = s.replace("paris saint germain", "psg").replace("paris saint-germain", "psg")
    s = re.sub(r"\b(fc|cf|cd|ud|sd|club|de|real)\b", " ", s)
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def sim(a, b):
    a, b = norm(a), norm(b)
    if not a or not b:
        return 0.0
    if a in b or b in a:
        return 1.0
    return SequenceMatcher(None, a, b).ratio()


def http(url, data=None, headers=None, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, data=data, headers=headers or SH)
            with urllib.request.urlopen(req, context=CTX, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:
            err = e
            time.sleep(2 * (i + 1))
    raise RuntimeError(f"{url[:90]}: {err}")


def sporty_all(sport=1, markets="1", extra_tournaments=()):
    """EVERY upcoming SportyBet event for a sport. pageSize=100 and NO option=1 (option=1 stops paging early:
    football gave 117 of 1532 games). Stops at SportyBet's own totalNum; retries empty bot-check pages."""
    base = (f"https://www.sportybet.com/api/ng/factsCenter/pcUpcomingEvents?sportId=sr%3Asport%3A{sport}"
            f"&marketId={urllib.parse.quote(markets)}&pageSize=100&pageNum=")
    evs, total = {}, None
    for page in range(1, 60):
        tours = []
        for i in range(4):
            try:
                d = (http(base + str(page)).get("data") or {})
            except Exception:
                d = {}
            total = d.get("totalNum") or total
            tours = d.get("tournaments") or []
            if tours or (total is not None and len(evs) >= total):
                break
            time.sleep(3 + 3 * i)
        if not tours:
            break
        for t in tours:
            for ev in t.get("events") or []:
                ev["_tour"] = f"{t.get('categoryName')} - {t.get('name')}"
                evs[ev["eventId"]] = ev
        if total is not None and len(evs) >= total:
            break
    for tid in extra_tournaments:
        try:
            d = http(base + f"1&tournamentId=sr%3Atournament%3A{tid}")
        except Exception:
            continue
        for t in (d.get("data") or {}).get("tournaments") or []:
            for ev in t.get("events") or []:
                ev["_tour"] = f"{t.get('categoryName')} - {t.get('name')}"
                evs[ev["eventId"]] = ev
    if total and len(evs) < 0.95 * total:
        print(f"WARNING: SportyBet list incomplete: {len(evs)} of {total} events")
    return list(evs.values())


def sporty_events(markets="1"):
    return sporty_all(1, markets, (7, 679, 34480, 17, 18, 8, 23, 35, 34, 52, 36, 37, 38))


def apif_keys():
    env = (ROOT / ".env").read_text(encoding="utf-8")
    m = re.search(r"API_KEYS\s*=\s*(.+)", env)
    return [k.strip().strip('"\'') for k in m.group(1).split(",") if k.strip()] if m else []


def apif_fixtures(day, keys):
    for k in keys:
        try:
            d = http(f"https://v3.football.api-sports.io/fixtures?date={day}&timezone=Africa/Lagos",
                     headers={"x-apisports-key": k, "Accept": "application/json"})
        except Exception:
            continue
        if d.get("errors"):
            continue
        return d.get("response") or []
    return None


_OP = {}


def op_avg(ko, home, away, side):
    """OddsPortal average 1X2 price for the backed side (the price the backtest bet at)."""
    import predict, collect
    from backtest import consensus
    day = datetime.strptime(ko, "%Y-%m-%d %H:%M").date()
    if day not in _OP:
        import picks
        games = list(predict.popular(day))
        if "_leagues" not in _OP:  # upcoming games from every tested league page (fetched once)
            L = json.loads((Path(__file__).parent / "leagues.json").read_text())
            t0 = int(time.time()); t1 = t0 + 8 * 86400
            _OP["_leagues"] = [g for lg in L["football_top"] + L["football_second"] + ["football/spain/copa-del-rey"]
                               for g in (picks._safe(picks.upcoming, lg, t0, t1) or [])]
        games += [g for g in _OP["_leagues"] if datetime.fromtimestamp(g["ts"]).date() == day]
        _OP[day] = games
    g = max(_OP[day], key=lambda g: sim(home, g["home"]) + sim(away, g["away"]), default=None)
    if not g or sim(home, g["home"]) + sim(away, g["away"]) < 1.4:
        return None
    _, mk, _ = collect.fetch_match_odds(g["eid"], "football", ["1X2_FT"], refresh=True)
    c = consensus(((mk.get((1, 2)) or {}).get(0.0) or {}).get("close") or {}, 3)
    return c[0][0 if side == "home" else 2] if c else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--book", action="store_true")
    ap.add_argument("--until", default="2099-01-01", help="only legs kicking off on or before this date")
    ap.add_argument("--pending-ok", action="store_true",
                    help="accept legs whose date is outside the free API-Football window when SportyBet + OddsPortal agree "
                         "(API vetting then happens the day before via validate_legs.py)")
    a = ap.parse_args()

    evs = sporty_events()
    print(f"SportyBet upcoming football events: {len(evs)}")
    keys = apif_keys()
    fx_cache = {}
    legs = []
    for ko, comp, home, away, side, p in [x for x in PICKS if x[0][:10] <= a.until]:
        t = datetime.strptime(ko, "%Y-%m-%d %H:%M").replace(tzinfo=LAGOS)
        fair = 1 / p
        cand = [e for e in evs if abs(e.get("estimateStartTime", 0) / 1000 - t.timestamp()) <= 3 * 3600]
        best = max(cand, key=lambda e: sim(home, e.get("homeTeamName")) + sim(away, e.get("awayTeamName")), default=None)
        score = best and sim(home, best.get("homeTeamName")) + sim(away, best.get("awayTeamName"))
        tag = f"{ko} {home} v {away} -> {('home ' + home) if side == 'home' else ('away ' + away)} ({p:.0%}, fair {fair:.2f})"
        if not best or score < 1.4:
            print(f"  NOT ON SPORTYBET  {tag}")
            continue
        m1 = next((m for m in best.get("markets") or [] if str(m.get("id")) == "1"), None)
        oc = None
        if m1:
            want = "1" if side == "home" else "3"
            oc = next((o for o in m1.get("outcomes") or [] if str(o.get("id")) == want), None)
        if not oc:
            print(f"  NO 1X2 PRICE      {tag}")
            continue
        odds = float(oc["odds"])
        # vet with API-Football: same day, both teams, not started
        day = t.strftime("%Y-%m-%d")
        if day not in fx_cache:
            fx_cache[day] = apif_fixtures(day, keys)
        fx = fx_cache[day]
        vet = "API-Football unavailable"
        if fx is None and a.pending_ok:
            vet = "OK (SportyBet + OddsPortal agree; API-Football check pending, done the day before)"
        if fx is not None:
            f = max(fx, key=lambda f: sim(home, f["teams"]["home"]["name"]) + sim(away, f["teams"]["away"]["name"]), default=None)
            if f and sim(home, f["teams"]["home"]["name"]) + sim(away, f["teams"]["away"]["name"]) >= 1.4:
                st = f["fixture"]["status"]["short"]
                vet = f"OK {f['league']['name']} | {f['teams']['home']['name']} v {f['teams']['away']['name']} | {f['fixture']['date'][11:16]} | {st}"
                if st != "NS":
                    vet = "FAIL status " + st
            else:
                vet = "FAIL not found in API-Football"
        avg = op_avg(ko, home, away, side)
        price_ok = avg is not None and odds >= avg - 0.005
        status = "OK " if price_ok and vet.startswith("OK") else "SKIP"
        print(f"  {status} {tag} | SportyBet {best['homeTeamName']} v {best['awayTeamName']} [{best['_tour']}] @ {odds:.2f}"
              f" vs OddsPortal avg {avg if avg is None else round(avg, 2)} {'OK' if price_ok else '(below avg: no edge)'} | vet: {vet}")
        if status == "OK ":
            legs.append({"ko": ko, "comp": comp, "game": f"{best['homeTeamName']} v {best['awayTeamName']}",
                         "pick": best["homeTeamName"] if side == "home" else best["awayTeamName"], "odds": odds, "p": p,
                         "sel": {"eventId": best["eventId"], "marketId": "1", "specifier": "", "outcomeId": oc["id"]}})

    booked = set()
    for f in (Path(__file__).parent / "reports").glob("booked_*.json"):
        data = json.loads(f.read_text())
        for t in data if isinstance(data, list) else []:  # other formats (basketball/HSH files) are not 1X2 tickets
            if isinstance(t, dict):
                booked |= {l["sel"]["eventId"] for l in t.get("legs") or [] if isinstance(l, dict) and "sel" in l}
    old = [l for l in legs if l["sel"]["eventId"] in booked]
    legs = [l for l in legs if l["sel"]["eventId"] not in booked]
    for l in old:
        print(f"  already booked earlier: {l['game']} -> {l['pick']}")
    print(f"\n{len(legs)} new legs pass price + vetting")
    if not a.book or not legs:
        return
    groups = {}
    for l in legs:
        groups.setdefault((l["ko"][:10], l["comp"]), []).append(l)
    tickets = []
    for (day, comp), L in sorted(groups.items()):
        for i in range(0, len(L), 3):  # 2-3 leg tickets, as backtested
            chunk = L[i:i + 3]
            if len(chunk) == 1 and tickets and tickets[-1][0][:10] == day and len(tickets[-1][1]) < 3:
                tickets[-1][1].extend(chunk)
            else:
                tickets.append((f"{day} {comp}", chunk))
    if len(tickets) > 1:
        tickets.append(("ALL legs (play as singles)", legs))
    out = []
    for name, L in tickets:
        d = http("https://www.sportybet.com/api/ng/orders/share",
                 data=json.dumps({"selections": [l["sel"] for l in L]}).encode())
        code = (d.get("data") or {}).get("shareCode")
        tot = 1.0
        for l in L:
            tot *= l["odds"]
        out.append({"ticket": name, "code": code, "odds": round(tot, 2), "legs": L})
        print(f"\n{name}: CODE {code} | total odds {tot:.2f} | {len(L)} legs")
        for l in L:
            print(f"   {l['ko']}  {l['game']}  -> {l['pick']} @ {l['odds']:.2f} ({l['p']:.0%})")
    (Path(__file__).parent / "reports" / f"booked_{datetime.now():%Y-%m-%d_%H%M}.json").write_text(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
