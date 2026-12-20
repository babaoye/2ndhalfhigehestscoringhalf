"""LIVE FOOTBALL PAPER LOG - forward test, no bets.
Every scan records, for each live game in an established league that API-Football also lists live:
  SportyBet live price (odds + no-vig chance) of 1X2, double chance, match total at current+0.5 / +1.5 (both sides),
  each team's goals at current+0.5 (both sides), GG/NG; plus both teams' live stats (shots, on target, xG, corners,
  possession, red cards) and minute/score.
Settled later from final scores (one API-Football request per date). After ~100-150 settled legs, `report` shows
which live signals beat SportyBet's price.

  python live_paper.py scan       log the games in play now
  python live_paper.py settle     fill in results of finished games
  python live_paper.py report     won% vs price, by market and by stats signal
"""
import csv, os, re, sys, time, unicodedata, requests
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from difflib import SequenceMatcher

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, 'live_paper.csv')
def _apif_key():
    """First API-Football key from API_KEYS in the project's .env (keys are never written in code)."""
    env = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '.env'), encoding='utf-8').read()
    return re.search(r"API_KEYS\s*=\s*([^,\s]+)", env).group(1).strip('"\'')

AF = {'x-apisports-key': _apif_key()}; FB = "https://v3.football.api-sports.io"
SB = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/129.0.0.0 Safari/537.36',
      'Accept': 'application/json, text/plain, */*', 'Content-Type': 'application/json;charset=UTF-8',
      'Referer': 'https://www.sportybet.com/ng/sport/football/live_list', 'Origin': 'https://www.sportybet.com', 'OperId': '2'}
src = open(os.path.join(HERE, 'archive.py'), encoding='utf-8').read()
FB_BIG = eval(re.search(r"FB_BIG = (\{.*?\})", src, re.S).group(1))
EXTRA = {('England', 'League Two'), ('Japan', 'J2 League'), ('Belgium', 'Challenger Pro League'), ('Czech-Republic', 'FNL'), ('Portugal', 'Liga 3'),
         ('France', 'Ligue 3'), ('France', 'National 1'), ('Argentina', 'Primera Nacional'), ('Denmark', '1. Division')}
BAN = ['cup', 'copa', 'pokal', 'coupe', 'coppa', 'taca', 'friendl', 'women', 'u21', 'u20', 'u19', 'u23', 'reserve', 'youth']
COLS = ['scanned', 'fixture', 'date', 'eventId', 'league', 'game', 'minute', 'status', 'score', 'ht', 'market', 'specifier', 'outcome', 'pick',
        'odds', 'p', 'sot_h', 'sot_a', 'sh_h', 'sh_a', 'xg_h', 'xg_a', 'cor_h', 'cor_a', 'pos_h', 'red_h', 'red_a', 'result']
STOP = {'fc', 'cf', 'sc', 'afc', 'ac', 'as', 'cd', 'ud', 'sk', 'fk', 'if', 'bk', 'sv', '1', 'de', 'the', 'club', 'calcio', 'ssc', 'rb'}

def norm(n):
    n = unicodedata.normalize('NFKD', n or '').encode('ascii', 'ignore').decode().lower()
    return ' '.join(w for w in re.sub(r'[^a-z0-9 ]', ' ', n).split() if w not in STOP)
def sim(a, b):
    a, b = norm(a), norm(b)
    if not a or not b: return 0
    r = SequenceMatcher(None, a, b).ratio()
    return max(r, 0.85) if (a in b or b in a) else r
def af(path, params):
    j = requests.get(f"{FB}/{path}", headers=AF, params=params, timeout=30).json()
    if j.get('errors') and not j.get('response'): raise SystemExit(f"API-Football: {j['errors']}")
    return j['response']
def quota():
    j = requests.get(f"{FB}/status", headers=AF, timeout=20).json()
    if not isinstance(j.get('response'), dict): return 0          # daily limit reached: API returns an error, no response
    r = j['response']['requests']
    return r['limit_day'] - r['current']
load = lambda: list(csv.DictReader(open(LOG, encoding='utf-8'))) if os.path.exists(LOG) else []
def save(rows):
    with open(LOG, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, COLS); w.writeheader(); w.writerows(rows)

def num(v):
    if v is None: return 0.0
    if isinstance(v, str): v = v.rstrip('%')
    try: return float(v)
    except ValueError: return 0.0

def scan(max_stats=None):
    left = quota()
    max_stats = min(max_stats or 30, left - 3)
    if max_stats < 1: raise SystemExit(f"only {left} API-Football requests left today")
    now = datetime.now(timezone.utc)
    d = requests.get(f"https://www.sportybet.com/api/ng/factsCenter/liveOrPrematchEvents?sportId=sr:sport:1&_t={int(time.time()*1000)}", headers=SB, timeout=25).json()
    evs = [{**e, 'lg': f"{t.get('categoryName')} - {t.get('name')}"} for t in d['data'] for e in t.get('events', [])
           if e.get('matchStatus') in ('H1', 'HT', 'H2') and (e.get('setScore') or '').count(':') == 1]
    live = [x for x in af('fixtures', {'live': 'all'}) if (x['league']['id'] in FB_BIG or (x['league']['country'], x['league']['name']) in EXTRA)
            and not any(b in x['league']['name'].lower() for b in BAN) and (x['fixture']['status']['elapsed'] or 0) >= 15]
    pairs = []
    for x in live:
        e = max(evs, key=lambda e: sim(e['homeTeamName'], x['teams']['home']['name']) + sim(e['awayTeamName'], x['teams']['away']['name']), default=None)
        if e and (sim(e['homeTeamName'], x['teams']['home']['name']) + sim(e['awayTeamName'], x['teams']['away']['name'])) / 2 >= 0.72: pairs.append((x, e))
    pairs.sort(key=lambda p: -(p[0]['fixture']['status']['elapsed'] or 0))
    print(f"now (Lagos) {(now + timedelta(hours=1)):%H:%M} | SportyBet live games {len(evs)} | established-league games live 15'+ matched {len(pairs)} | stats calls allowed {max_stats}")
    rows = load(); added = 0; shown = []
    for x, e in pairs[:max_stats]:
        time.sleep(6.5)                                     # free plan: 10 requests per minute
        st = af('fixtures/statistics', {'fixture': x['fixture']['id']})
        if len(st) != 2: continue
        S = [{s['type']: s['value'] for s in t['statistics']} for t in st]
        if st[0]['team']['id'] != x['teams']['home']['id']: S = S[::-1]
        g = lambda k, i: num(S[i].get(k))
        try: dd = requests.get(f"https://www.sportybet.com/api/ng/factsCenter/event?eventId={e['eventId']}", headers=SB, timeout=20).json().get('data') or {}
        except Exception: continue
        hs, as_ = (int(v) for v in e['setScore'].split(':')); cur = hs + as_
        ht = x['score']['halftime']; htxt = f"{ht['home']}:{ht['away']}" if ht['home'] is not None and x['fixture']['status']['short'] in ('2H',) else ''
        base = {'scanned': f"{now:%Y-%m-%d %H:%M}", 'fixture': x['fixture']['id'], 'date': x['fixture']['date'][:10], 'eventId': e['eventId'], 'league': e['lg'],
                'game': f"{e['homeTeamName']} v {e['awayTeamName']}", 'minute': x['fixture']['status']['elapsed'], 'status': e['matchStatus'], 'score': e['setScore'], 'ht': htxt,
                'sot_h': g('Shots on Goal', 0), 'sot_a': g('Shots on Goal', 1), 'sh_h': g('Total Shots', 0), 'sh_a': g('Total Shots', 1),
                'xg_h': g('expected_goals', 0), 'xg_a': g('expected_goals', 1), 'cor_h': g('Corner Kicks', 0), 'cor_a': g('Corner Kicks', 1),
                'pos_h': g('Ball Possession', 0), 'red_h': g('Red Cards', 0), 'red_a': g('Red Cards', 1), 'result': ''}
        want = {('18', f"total={cur + 0.5:g}"), ('18', f"total={cur + 1.5:g}"), ('19', f"total={hs + 0.5:g}"), ('20', f"total={as_ + 0.5:g}")}
        for m in dd.get('markets', []):
            if m.get('status', 0) != 0: continue
            mid, spec = m['id'], m.get('specifier') or ''
            if not (mid in ('1', '10', '29') or (mid, spec) in want): continue
            o = [(oc['id'], oc.get('desc'), float(oc['odds'])) for oc in m['outcomes'] if oc.get('isActive', 1) and float(oc.get('odds') or 0) > 1]
            if len(o) < 2: continue
            t = sum(1 / od for _, _, od in o)
            for oid, desc, od in o:
                rows.append({**base, 'market': mid, 'specifier': spec, 'outcome': oid, 'pick': f"{m.get('desc')} - {desc}", 'odds': od, 'p': round((1 / od) / t, 4)}); added += 1
        shown.append(base)
    save(rows)
    print(f"logged {added} live prices from {len(shown)} games (paper only, no bets) | log size {len(rows)} | API requests left today {quota()}")
    for b in shown:
        print(f"  {b['minute']:>3}' {b['game']} {b['score']} ({b['league']}) | on target {b['sot_h']:.0f}-{b['sot_a']:.0f} | shots {b['sh_h']:.0f}-{b['sh_a']:.0f} | xG {b['xg_h']:.2f}-{b['xg_a']:.2f} | corners {b['cor_h']:.0f}-{b['cor_a']:.0f}{' | RED' if b['red_h'] or b['red_a'] else ''}")

def won(r, fh, fa):
    m, oc, spec = r['market'], r['outcome'], r['specifier']
    if m == '1': return {'1': fh > fa, '2': fh == fa, '3': fh < fa}[oc]
    if m == '10': return {'9': fh >= fa, '10': fh != fa, '11': fh <= fa}[oc]
    if m == '29': return (fh > 0 and fa > 0) == (oc == '74')
    L = float(spec.split('=')[1]); v = {'18': fh + fa, '19': fh, '20': fa}[m]
    return v > L if oc == '12' else v < L

def settle():
    rows = load(); todo = [r for r in rows if not r['result']]
    done = 0
    for d in sorted({r['date'] for r in todo}):
        fx = {str(x['fixture']['id']): x for x in af('fixtures', {'date': d})}
        for r in todo:
            x = fx.get(r['fixture'])
            if r['date'] != d or not x or x['fixture']['status']['short'] not in ('FT', 'AET', 'PEN'): continue
            ft = x['score']['fulltime']; r['result'] = 'WON' if won(r, ft['home'], ft['away']) else 'LOST'; done += 1
    save(rows); print(f"settled {done} | open {sum(not r['result'] for r in rows)} | total {len(rows)}")

def report():
    rows = [r for r in load() if r['result']]
    if not rows: print("nothing settled yet"); return
    def line(L, t):
        n = len(L); w = sum(r['result'] == 'WON' for r in L)
        print(f"  {t[:58]:58s} {n:4d} | won {w/n*100:5.1f}% vs price {sum(float(r['p']) for r in L)/n*100:5.1f}% | profit/bet {sum(float(r['odds'])-1 if r['result']=='WON' else -1 for r in L)/n*100:+6.1f}%")
    print(f"settled legs: {len(rows)} from {len({r['fixture'] for r in rows})} games")
    g = defaultdict(list)
    for r in rows: g[r['pick'].split(' - ')[0].split(' Over/Under')[0] + ' - ' + r['pick'].split(' - ')[-1].split(' ')[0]].append(r)
    print("BY MARKET / SIDE"); [line(L, k) for k, L in sorted(g.items(), key=lambda kv: -len(kv[1])) if len(L) >= 5]
    f = lambda r, k: float(r[k] or 0)
    print("SIGNALS (price 55-90% only)")
    P = [r for r in rows if 0.55 <= float(r['p']) <= 0.90]
    over = [r for r in P if r['market'] == '18' and r['outcome'] == '12']
    line([r for r in over if min(f(r, 'sot_h'), f(r, 'sot_a')) >= 2], "Over next goal, both teams 2+ on target")
    line([r for r in over if min(f(r, 'sot_h'), f(r, 'sot_a')) < 1], "Over next goal, one team 0 on target")
    und = [r for r in P if r['market'] == '18' and r['outcome'] == '13']
    line([r for r in und if f(r, 'sot_h') + f(r, 'sot_a') <= 3], "Under, 3 or fewer shots on target in total")
    fav = [r for r in P if r['market'] == '1' and r['outcome'] in ('1', '3')]
    dom = lambda r: (f(r, 'sot_h') - f(r, 'sot_a')) * (1 if r['outcome'] == '1' else -1)
    line([r for r in fav if dom(r) >= 3], "Winner, team with 3+ more shots on target")
    line([r for r in fav if dom(r) <= -2], "Winner, team being out-shot on target by 2+")

if __name__ == '__main__':
    cmd = (sys.argv[1:] or ['scan'])[0]
    {'scan': scan, 'settle': settle, 'report': report}[cmd]()
