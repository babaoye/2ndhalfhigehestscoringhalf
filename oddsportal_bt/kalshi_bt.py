"""Calibration of Kalshi pre-game prices on settled sports markets (kalshi_collect.py data).

Pre-game chance p = mid of the yes bid/ask in the last hourly candle that ends at or before the game start
(tracking/kalshi_pre, kalshi_candles.py) when the spread is <= 0.10, else the last traded price before the start.
NOT the `previous_*` fields of the market list: those are "24h before the download", i.e. usually AFTER the game
(the first run on 22 Dec used them and showed 0.72 'winning' 98%; that output is kept as *_INVALID_postgame_prices).
Both sides are scored (yes at p, no at 1-p). Family = sport x market type from the series ticker.
TRAIN = older half of each family's markets (by close time), TEST = newer half.
Writes reports/kalshi_calib.json, printout reports/kalshi_bt_out.txt.

    python kalshi_bt.py
"""
import glob, json, re, statistics as st
from collections import defaultdict
from pathlib import Path

DIR = Path(__file__).parent.parent / "tracking" / "kalshi"
BASKET = re.compile(r"NBA|WNBA|NCAAMB|NCAAWB|NCAAB|EUROLEAGUE|EUROCUP|FIBA|ACB|BSL|ABA|KBL|NBL|JBLEAGUE|BBL|LNB|BDS|EUROBASKET|BBALL|BCL|VTB|LPB|CBA|PBA|BBW|WDBBL|LEGABASKET|BBSERIEA")
HOCKEY = re.compile(r"NHL|IIHF|KHL|SHL|AHL|HOCKEY")
TENNIS = re.compile(r"ATP|WTA|TENNIS|ITF|CHALL")
CRICKET = re.compile(r"T20|IPL|CRICKET|ODI|BBLT")


def family(series):
    s = series[2:] if series.startswith("KX") else series
    sport = "basketball" if BASKET.search(s) else "hockey" if HOCKEY.search(s) else "tennis" if TENNIS.search(s) else \
        "cricket" if CRICKET.search(s) else "football"
    for pat, name in ((r"CORNER", "corners"), (r"SHOT", "shots"), (r"1HTEAMTOTAL|1HTT", "1H team total"), (r"TEAMTOTAL", "team total"),
                      (r"1HTOTAL", "1H total"), (r"2HTOTAL", "2H total"), (r"[1-4]QTOTAL", "quarter total"), (r"[1-3]PTOTAL", "period total"),
                      (r"1HSPREAD", "1H spread"), (r"2HSPREAD", "2H spread"), (r"[1-4]QSPREAD", "quarter spread"),
                      (r"1HBTTS|2HBTTS", "half BTTS"), (r"BTTS", "BTTS"), (r"TOTAL", "total"), (r"SPREAD", "spread"),
                      (r"PTS$|POINTS", "player points"), (r"REB$", "player rebounds"), (r"AST$", "player assists"), (r"3PT", "player 3PT"),
                      (r"PRA$", "player PRA"), (r"GAMES", "games total"), (r"ACES", "aces"), (r"GAME$", "winner")):
        if re.search(pat, s):
            return f"{sport} | {name}"
    return f"{sport} | other"


PRE = Path(__file__).parent.parent / "tracking" / "kalshi_pre"
_PRE = {}


def load_pre():
    for f in PRE.glob("*.jsonl"):
        for l in open(f, encoding="utf-8"):
            try:
                r = json.loads(l)
            except ValueError:
                continue
            _PRE[r["ticker"]] = r


def price(m):
    r = _PRE.get(m["ticker"])
    if not r:
        return None
    b, a, last = r.get("bid"), r.get("ask"), r.get("last")
    if b and a and 0 < b < a < 1 and a - b <= 0.10:
        return (a + b) / 2
    return last if last and 0 < last < 1 else None


def main():
    load_pre()
    print(f"{len(_PRE)} pre-game prices loaded from {PRE}")
    fam = defaultdict(list)
    for f in glob.glob(str(DIR / "KX*.jsonl")):
        ser = Path(f).stem
        for l in open(f, encoding="utf-8"):
            m = json.loads(l)
            p = price(m)
            if p is None or not float(m.get("volume_fp") or 0) > 0:
                continue
            fam[family(ser)].append((m["close_time"], p, m["result"] == "yes", ser))
    bins = [round(0.70 + 0.05 * i, 2) for i in range(6)]
    out, lines = {}, []
    for fm in sorted(fam):
        rows = sorted(fam[fm])
        cut = rows[len(rows) // 2][0]
        R = defaultdict(lambda: [0, 0, 0, 0, 0.0])
        for t, p, yes, ser in rows:
            for q, won in ((p, yes), (1 - p, not yes)):
                b = next((b for b in reversed(bins) if q >= b), None)
                if b is None or q >= 0.99:
                    continue
                r = R[b]; test = t >= cut
                r[2 if test else 0] += 1; r[3 if test else 1] += won; r[4] += q
        if not any(sum(r[i] for i in (0, 2)) >= 100 for r in R.values()):
            continue
        lines.append(f"\n== {fm}  ({len(rows)} markets, {rows[0][0][:10]} to {rows[-1][0][:10]})")
        for b in bins:
            r = R.get(b)
            if not r or r[0] + r[2] < 50:
                continue
            n = r[0] + r[2]
            tr = r[1] / r[0] if r[0] else None
            te = r[3] / r[2] if r[2] else None
            lines.append(f"  Kalshi {b:.2f}-{b + .05:.2f} (avg {r[4] / n:.3f}): real {(r[1] + r[3]) / n:.1%} n={n}  "
                         f"TRAIN {'-' if tr is None else f'{tr:.1%}'} ({r[0]})  TEST {'-' if te is None else f'{te:.1%}'} ({r[2]})")
            out[f"{fm}|{b:.2f}"] = {"n": n, "avg_p": r[4] / n, "won": (r[1] + r[3]) / n, "n_train": r[0], "train": tr, "n_test": r[2], "test": te}
    txt = "\n".join(lines)
    print(txt)
    Path("reports/kalshi_bt_out.txt").write_text(txt, encoding="utf-8")
    json.dump(out, open("reports/kalshi_calib.json", "w"), indent=1)


if __name__ == "__main__":
    main()
