"""Odds archive: API-Football / API-Basketball only keep bookmaker odds for ~7 days, so save every finished game in our
approved leagues together with its pre-match odds before they disappear. Run at least once a week (every session is fine);
backtests then read archive/*.pkl instead of being limited to last week.

  python archive.py            save the last 7 days (skips games already saved)
  python archive.py status     how many games per sport / week are saved
"""
import os, pickle, re, sys, time, requests
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta

def _apif_key():
    """First API-Football key from API_KEYS in the project's .env (keys are never written in code)."""
    env = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '.env'), encoding='utf-8').read()
    return re.search(r"API_KEYS\s*=\s*([^,\s]+)", env).group(1).strip('"\'')

KEY = {'x-apisports-key': _apif_key()}
DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'archive')
API = {'football': "https://v3.football.api-sports.io", 'basketball': "https://v1.basketball.api-sports.io"}
# football: our BIG leagues plus pro lower divisions in these countries (same groups as the bt_lower backtest)
FB_BIG = {2, 3, 39, 40, 41, 45, 48, 61, 62, 66, 71, 72, 78, 79, 81, 88, 89, 94, 98, 103, 106, 113, 119, 128, 135, 136, 137, 140, 141, 143, 144, 172, 179,
          181, 188, 197, 203, 207, 210, 218, 235, 253, 262, 268, 271, 283, 286, 288, 292, 307, 318, 332, 333, 345, 848}
FB_CTRY = {'England', 'Germany', 'Spain', 'Italy', 'France', 'Netherlands', 'Portugal', 'Scotland', 'Belgium', 'Turkey', 'Austria', 'Switzerland',
           'Denmark', 'Sweden', 'Norway', 'Brazil', 'Argentina', 'USA', 'Mexico', 'Japan', 'Poland', 'Czech-Republic', 'Greece', 'South-Korea'}
FB_BAN = ['women', 'u21', 'u20', 'u19', 'u23', 'u18', 'u17', 'youth', 'reserve', 'friendl', ' ii', 'amateur', 'jong ', 'regional', 'oberliga',
          'tercera', 'serie d', 'national 2', 'national 3', 'landesliga', 'non league', 'isthmian', 'northern premier', 'southern league']
# basketball: approved senior men's leagues (API-Basketball league ids)
BK_OK = {12, 31, 56, 120, 194, 26, 91, 32, 198, 2, 1, 40, 117, 202, 18, 72, 104, 52, 45, 51, 74, 82,
         116}   # NCAA men (halves are stored as quarter_2 / quarter_4) - archived so it can be backtested once teams have 8+ games

FB_PER_RUN = 20     # football odds requests per run (runs twice a day = ~50/day incl. fixture lists; leaves ~50 of the free 100/day for live scans)

def get(sport, path, params):
    for _ in range(8):
        try:
            j = requests.get(f"{API[sport]}/{path}", headers=KEY, timeout=30, params=params).json()
            err = str(j.get('errors')).lower()
            if 'for the day' in err or ('request limit' in err and 'minute' not in err): raise SystemExit(f"{sport} API daily request limit reached - run again after midnight UTC (01:00 Lagos)")
            if 'minute' in err or 'too many' in err: time.sleep(65); continue       # per-minute limit (free plan 10/min): wait, don't quit
            if j.get('errors') and not j.get('response'): time.sleep(8); continue
            return j.get('response', [])
        except Exception: time.sleep(2)
    return []

def wanted(sport, x):
    if sport == 'basketball':
        return x['league']['id'] in BK_OK and x['status']['short'] in ('FT', 'AOT') and x['scores']['home'].get('quarter_2') is not None
    if x['fixture']['status']['short'] not in ('FT', 'AET', 'PEN') or x['score']['halftime']['home'] is None: return False
    if any(b in f"{x['league']['name']} {x['teams']['home']['name']} {x['teams']['away']['name']}".lower() for b in FB_BAN): return False
    return x['league']['id'] in FB_BIG or x['league']['country'] in FB_CTRY

gid = lambda sport, x: x['id'] if sport == 'basketball' else x['fixture']['id']
path = lambda sport: os.path.join(DIR, f"{sport}_odds.pkl")
load = lambda sport: pickle.load(open(path(sport), 'rb')) if os.path.exists(path(sport)) else {}

def save_week():
    os.makedirs(DIR, exist_ok=True)
    today = datetime.now(timezone.utc).date()
    dates = [(today - timedelta(days=k)).isoformat() for k in range(7, -1, -1)]
    for sport in ('basketball', 'football'):
        A = load(sport)
        games = [x for d in dates for x in get(sport, 'games' if sport == 'basketball' else 'fixtures', {'date': d}) if wanted(sport, x)]
        new = [x for x in games if gid(sport, x) not in A]
        if sport == 'basketball':
            with ThreadPoolExecutor(5) as ex:
                got = list(ex.map(lambda x: (x, get(sport, 'odds', {'game': gid(sport, x)})), new))
        else:
            # free plan: 100/day, 10/min -> one request every 6.5 s, top leagues first, newest first, capped per run
            new.sort(key=lambda x: (x['league']['id'] not in FB_BIG, -x['fixture']['timestamp']))
            got = []
            for x in new[:FB_PER_RUN]:
                try: got.append((x, get(sport, 'odds', {'fixture': gid(sport, x)})))
                except SystemExit as e: print(e); break
                time.sleep(6.5)
        added = 0
        for x, o in got:
            if o: A[gid(sport, x)] = {'game': x, 'odds': o, 'saved': today.isoformat()}; added += 1
        pickle.dump(A, open(path(sport), 'wb'))
        print(f"{sport}: {len(games)} finished games {dates[0]}..{dates[-1]} | new with odds saved {added} | archive total {len(A)}")

def status():
    for sport in ('basketball', 'football'):
        A = load(sport)
        ts = lambda v: v['game']['timestamp'] if sport == 'basketball' else v['game']['fixture']['timestamp']
        day = lambda v: datetime.fromtimestamp(ts(v), tz=timezone.utc).date()
        wk = Counter((day(v) - timedelta(days=day(v).weekday())).isoformat() for v in A.values())
        print(f"{sport}: {len(A)} games with odds | by week starting: {dict(sorted(wk.items()))}")

if __name__ == '__main__':
    status() if (sys.argv[1:] or [''])[0] == 'status' else (save_week(), status())
