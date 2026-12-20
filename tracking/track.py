"""Pick log: every pick we book, with odds and result, so we can measure (on games the rules never saw) which bets hold up.

  python track.py add <SHARECODE> <sport> [source.json]   log every leg of a booked SportyBet code (optionally enrich from a scan's json)
  python track.py settle                                  fill in results for finished picks (read back from SportyBet)
  python track.py report                                  win rate vs SportyBet's expected rate, by sport / bet / league tier
"""
import csv, json, os, sys, time, requests
from collections import defaultdict
from datetime import datetime, timezone, timedelta

LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'picks_log.csv')
COLS = ['logged', 'sport', 'kickoff_lagos', 'league', 'tier', 'game', 'pick', 'odds', 'p_sportybet', 'evidence', 'eventId', 'marketId', 'specifier', 'outcomeId', 'code', 'result']
H = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/129.0.0.0 Safari/537.36',
     'Accept': 'application/json, text/plain, */*', 'Referer': 'https://www.sportybet.com/ng/', 'Origin': 'https://www.sportybet.com', 'OperId': '2'}
lag = lambda ms: (datetime.fromtimestamp(ms / 1000, tz=timezone.utc) + timedelta(hours=1)).strftime('%Y-%m-%d %H:%M')

def load():
    if not os.path.exists(LOG): return []
    with open(LOG, newline='', encoding='utf-8') as f: return list(csv.DictReader(f))
def save(rows):
    with open(LOG, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=COLS); w.writeheader(); w.writerows(rows)
def share(code):
    url = f"https://www.sportybet.com/api/ng/orders/share/{code}"
    try:
        return (requests.get(url, headers=H, timeout=25).json().get('data') or {}).get('outcomes') or []
    except (ValueError, requests.RequestException):  # empty 202 bot check or dropped TLS handshake; urllib usually gets through
        import ssl, urllib.request, certifi
        req = urllib.request.Request(url, headers=H)
        with urllib.request.urlopen(req, context=ssl.create_default_context(cafile=certifi.where()), timeout=25) as r:
            return (json.loads(r.read().decode('utf-8')).get('data') or {}).get('outcomes') or []

def add(code, sport, src=None):
    rows = load(); have = {(r['eventId'], r['marketId'], r['specifier'], r['outcomeId']) for r in rows}
    extra = {}
    if src:
        for s in json.load(open(src, encoding='utf-8')):
            extra[s['eventId']] = s
    n = 0
    for o in share(code):
        m = o['markets'][0]; x = m['outcomes'][0]
        key = (o['eventId'], m['id'], m.get('specifier') or '', x['id'])
        if key in have: continue
        e = extra.get(o['eventId'], {})
        cat = o.get('sport', {}).get('category', {})
        rows.append({'logged': datetime.now(timezone.utc).strftime('%Y-%m-%d'), 'sport': sport, 'kickoff_lagos': lag(o['estimateStartTime']),
                     'league': e.get('league') or f"{cat.get('name')} - {cat.get('tournament', {}).get('name')}", 'tier': e.get('tier', ''),
                     'game': f"{o['homeTeamName']} v {o['awayTeamName']}", 'pick': f"{m.get('desc')} - {x.get('desc')}", 'odds': x.get('odds'),
                     'p_sportybet': f"{e['p']:.3f}" if 'p' in e else '', 'evidence': e.get('why', ''), 'eventId': o['eventId'], 'marketId': m['id'],
                     'specifier': m.get('specifier') or '', 'outcomeId': x['id'], 'code': code, 'result': ''})
        have.add(key); n += 1
    save(rows); print(f"logged {n} new picks from {code} ({len(rows)} in log)")

def settle():
    rows = load(); done = 0
    for code in sorted({r['code'] for r in rows if not r['result']}):
        res = {(o['eventId'], o['markets'][0]['outcomes'][0]['id']): o['markets'][0]['outcomes'][0].get('isWinning') for o in share(code)}
        for r in rows:
            if r['code'] == code and not r['result']:
                w = res.get((r['eventId'], r['outcomeId']))
                if w in (0, 1): r['result'] = 'WON' if w == 1 else 'LOST'; done += 1
    save(rows); print(f"settled {done} picks | still open: {sum(not r['result'] for r in rows)}")

def report():
    rows = [r for r in load() if r['result']]
    def line(L, title):
        n = len(L); w = sum(r['result'] == 'WON' for r in L)
        ps = [float(r['p_sportybet']) for r in L if r['p_sportybet']]
        prof = sum(float(r['odds']) - 1 if r['result'] == 'WON' else -1 for r in L) / n * 100
        print(f"  {title[:46]:46s} {n:4d} settled | won {w/n*100:5.1f}% | SportyBet expected {(sum(ps)/len(ps)*100 if ps else 0):5.1f}% | profit per bet {prof:+5.1f}%")
    print("ALL"); line(rows, 'all picks') if rows else print("  nothing settled yet")
    for key in ('sport', 'tier'):
        g = defaultdict(list)
        for r in rows: g[r[key] or '-'].append(r)
        print(f"BY {key.upper()}"); [line(L, k) for k, L in sorted(g.items())]
    g = defaultdict(list)
    for r in rows:
        k = r['pick'].split(' - ')[0]
        if r['marketId'] in ('19', '20'): k = 'Home team total' if r['marketId'] == '19' else 'Away team total'
        elif r['sport'].endswith('-live'): k = f"LIVE {r['sport'][:-5]} total"
        g[k].append(r)
    print("BY BET TYPE"); [line(L, k) for k, L in sorted(g.items(), key=lambda kv: -len(kv[1]))]

if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'report'
    if cmd == 'add': add(sys.argv[2], sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else None)
    elif cmd == 'settle': settle()
    else: report()
