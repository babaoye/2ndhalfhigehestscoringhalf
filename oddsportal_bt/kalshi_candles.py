"""Kalshi PRE-GAME prices for every settled market saved by kalshi_collect.py (tracking/kalshi/*.jsonl).

Why: the `previous_price` fields saved by kalshi_collect.py are "24 hours before the download", which for most markets is
AFTER the game (results already known). That made the first kalshi_bt.py run meaningless (0.72 'won' 98%).
Fix: Kalshi's public event candlesticks (one call per event = every market of that game), hourly, and keep the last
candle that ENDS at or before the game start.
Game start = occurrence_datetime - 3h (checked 22 Dec on NBA SAC-ORL, EPL CFC-AVL, NHL CAR-VGK: occurrence = start + 3h)
and never later than close_time - 2h.

  python kalshi_candles.py            -> tracking/kalshi_pre/{SERIES}.jsonl  {ticker, bid, ask, last, t}
Resumable: events already in the output are skipped. Virtual / e-sports series are skipped.
"""
import collections, datetime as dt, json, os, sys, threading, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).parent
SRC = HERE.parent / "tracking" / "kalshi"
OUT = HERE.parent / "tracking" / "kalshi_pre"
B = "https://api.elections.kalshi.com/trade-api/v2"
VIRTUAL = ("ESOCCER", "EBASKETBALL", "EFOOTBALL", "ETENNIS", "EHOCKEY")
LOCK = threading.Lock()
_last = [0.0]


def ts(s):
    # Python 3.10 fromisoformat needs 0, 3 or 6 fraction digits; Kalshi sometimes sends 2
    s = s.replace("Z", "+00:00")
    if "." in s:
        head, rest = s.split(".", 1)
        i = 0
        while i < len(rest) and rest[i].isdigit():
            i += 1
        s = head + "." + rest[:i].ljust(6, "0")[:6] + rest[i:]
    return int(dt.datetime.fromisoformat(s).timestamp())


def get(u, tries=4):
    for k in range(tries):
        with LOCK:  # <= ~12 requests/s overall
            w = _last[0] + 0.085 - time.time()
            if w > 0:
                time.sleep(w)
            _last[0] = time.time()
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=40))
        except Exception as e:
            if "429" in str(e):
                time.sleep(5 * (k + 1))
            elif k == tries - 1:
                return None
            else:
                time.sleep(2)
    return None


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def do_event(ser, ev, mk):
    occ = min(ts(m["occurrence_datetime"]) for m in mk if m.get("occurrence_datetime"))
    close = min(ts(m["close_time"]) for m in mk)
    start = min(occ - 3 * 3600, close - 2 * 3600)
    opn = min(ts(m["open_time"]) for m in mk)
    lo = max(opn, start - 72 * 3600)
    if start <= lo:
        return []
    d = get(f"{B}/series/{ser}/events/{ev}/candlesticks?start_ts={lo}&end_ts={start}&period_interval=60")
    if not d or "market_candlesticks" not in d:
        return None
    tick = d.get("market_tickers") or [m["ticker"] for m in mk]
    out = []
    for t, cs in zip(tick, d["market_candlesticks"]):
        cs = [c for c in (cs or []) if c["end_period_ts"] <= start]
        if not cs:
            continue
        c = cs[-1]
        bid, ask = num((c.get("yes_bid") or {}).get("close_dollars")), num((c.get("yes_ask") or {}).get("close_dollars"))
        last = None
        for c2 in reversed(cs):  # last traded price before start
            p = num((c2.get("price") or {}).get("close_dollars"))
            if p is not None:
                last = p
                break
        out.append({"ticker": t, "event": ev, "bid": bid, "ask": ask, "last": last, "t": c["end_period_ts"], "start": start})
    return out


def main():
    OUT.mkdir(exist_ok=True)
    todo = []
    EMPTY = {l.strip()[6:] for l in open(OUT / "_empty.txt", encoding="utf-8")} if (OUT / "_empty.txt").exists() else set()
    for f in sorted(SRC.glob("*.jsonl")):
        ser = f.stem
        if any(v in ser for v in VIRTUAL):
            continue
        evs = collections.defaultdict(list)
        for l in open(f, encoding="utf-8"):
            try:
                m = json.loads(l)
            except ValueError:
                continue
            if m.get("occurrence_datetime") and m.get("close_time") and m.get("open_time"):
                evs[m["event_ticker"]].append(m)
        of = OUT / f"{ser}.jsonl"
        done = set(EMPTY)
        if of.exists():
            done |= {json.loads(l)["event"] for l in open(of, encoding="utf-8") if l.strip()}
        todo += [(ser, e, mk) for e, mk in evs.items() if e not in done]
    print(f"{len(todo)} events to fetch", flush=True)
    n = [0, 0]

    def job(x):
        ser, ev, mk = x
        r = do_event(ser, ev, mk)
        with LOCK:
            n[0] += 1
            if r:
                with open(OUT / f"{ser}.jsonl", "a", encoding="utf-8") as fh:
                    for row in r:
                        fh.write(json.dumps(row) + "\n")
                n[1] += len(r)
            elif r == []:
                with open(OUT / "_empty.txt", "a", encoding="utf-8") as fh:
                    fh.write(f"EMPTY {ev}\n")
            if n[0] % 500 == 0:
                print(f"  {n[0]}/{len(todo)} events, {n[1]} market prices", flush=True)

    with ThreadPoolExecutor(6) as ex:
        list(ex.map(job, todo))
    print(f"done: {n[0]} events, {n[1]} market prices", flush=True)


if __name__ == "__main__":
    main()
