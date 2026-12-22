"""Collect settled Kalshi sports markets (free public API, no key) for backtesting market-implied chances.

Each market keeps: result (yes/no), previous_price (price 24h before close = pre-game for a game market), previous yes
bid/ask, strike, titles, close time, volume. Series are chosen by ticker pattern (corners, totals, team totals,
halves/quarters, spreads, player points/rebounds/assists/shots, tennis games). Output: ../tracking/kalshi/{SERIES}.jsonl
(rewritten each run: settled markets only, newest first as the API returns them).

    python kalshi_collect.py                 all matching series
    python kalshi_collect.py KXEPLCORNERS    one series
"""
import json, re, sys, time
from pathlib import Path

from espn_bpi_collect import g

B = "https://api.elections.kalshi.com/trade-api/v2"
OUT = Path(__file__).parent.parent / "tracking" / "kalshi"
PAT = re.compile(r"CORNER|SHOT|TOTAL|SPREAD|PTS$|REB$|AST$|3PT|PRA$|GAMES|ACES|BTTS|GAME$")
SKIP = re.compile(r"SERIES|CHAMP$|WINNER|MVP|DRAFT|SEASON|WINS$|DOTA|CS2|LOL|VALORANT|ESPORT|MLBF5|NFL|NCAAF|MLB|PGA|GOLF|F1|NASCAR|UFC|BOX")
KEEP = ("ticker", "event_ticker", "title", "yes_sub_title", "no_sub_title", "floor_strike", "cap_strike", "strike_type", "result",
        "previous_price_dollars", "previous_yes_bid_dollars", "previous_yes_ask_dollars", "last_price_dollars",
        "open_time", "close_time", "occurrence_datetime", "volume_fp", "open_interest_fp")


def series_list():
    s = g(B + "/series?category=Sports") or {}
    return [x for x in s.get("series") or [] if PAT.search(x["ticker"]) and not SKIP.search(x["ticker"])]


def collect(ticker):
    rows, cur = [], ""
    for _ in range(200):
        d = g(f"{B}/markets?series_ticker={ticker}&status=settled&limit=1000" + (f"&cursor={cur}" if cur else ""))
        if not d:
            break
        rows += [{k: m.get(k) for k in KEEP} for m in d.get("markets") or [] if m.get("result") in ("yes", "no")]
        cur = d.get("cursor") or ""
        time.sleep(0.25)
        if not cur:
            break
    if rows:
        with (OUT / f"{ticker}.jsonl").open("w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")
    return len(rows)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    sers = [{"ticker": t} for t in sys.argv[1:]] or series_list()
    print(f"{len(sers)} series to collect", flush=True)
    tot = 0
    for i, s in enumerate(sers, 1):
        n = collect(s["ticker"])
        tot += n
        if n:
            print(f"  [{i}/{len(sers)}] {s['ticker']}: {n} settled markets", flush=True)
    (OUT / "series.json").write_text(json.dumps(sers, indent=0), encoding="utf-8")
    print(f"done: {tot} settled markets", flush=True)


if __name__ == "__main__":
    main()
