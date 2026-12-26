"""MODUS Super Series darts: every match's stats from modussuperseries.com (free, public, no login; no robots.txt).

Found 26 Dec 2026: match pages https://modussuperseries.com/match-db-stats.php?match_id=N (N = 1 .. ~21,900,
Sep 2022 -> now; some ids are empty "Match Not Found") give date/time, series, group, week, both players, legs
score, 3-dart average, 100+, 140+, 180s, checkouts (hit/attempts), checkout %, high checkout, ton+ checkouts.
Before this, our only MODUS 180 data was Flashscore 2020 (1,435 matches).

Output: tracking/darts/modus/matches.jsonl   one line per match (parsed)
        tracking/darts/modus/raw/{id//1000}.jsonl.gz   raw HTML of the stats section (never edited)
        tracking/darts/modus/done.txt         ids already fetched (found or empty)
Polite: 3 parallel requests, ~4/s. Resumable.
    python modus_collect.py              ids 1 .. last found + 300
    python modus_collect.py status
"""
import gzip, html, json, re, sys, threading, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).parent
OUT = HERE.parent / "tracking" / "darts" / "modus"
URL = "https://modussuperseries.com/match-db-stats.php?match_id={}"
LOCK = threading.Lock()
_last = [0.0]


def get(i, tries=4):
    for k in range(tries):
        with LOCK:
            w = _last[0] + 0.25 - time.time()
            if w > 0:
                time.sleep(w)
            _last[0] = time.time()
        try:
            req = urllib.request.Request(URL.format(i), headers={"User-Agent": "Mozilla/5.0 (research; low rate)"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode("utf-8", "ignore")
        except Exception:
            time.sleep(3 * (k + 1))
    return None


def num(s):
    s = re.sub(r"<[^>]+>", "", s or "").strip().replace("%", "")
    try:
        return float(s) if "." in s else int(s)
    except ValueError:
        return s or None


def parse(i, t):
    a, b = t.find('<section class="match-stats">'), t.find("</section>", t.find('<section class="match-stats">'))
    sec = t[a:b] if a >= 0 else ""
    if not sec or "Match Not Found" in sec:
        return sec, None
    right = re.search(r'<div class="meta-right">(.*?)</div>', sec, re.S)
    tabs = [html.unescape(x).strip() for x in re.findall(r'class="tab">([^<]*)</a>', right.group(1) if right else "")]
    week = re.findall(r'class="tab">(Week \d+)</a>', sec)
    names = [html.unescape(re.sub(r"<[^>]+>", "", x)).strip() for x in re.findall(r'<div class="player-name[^"]*">(.*?)</div>', sec, re.S)]
    score = [num(x) for x in re.findall(r'<div class="score-area">\s*<span[^>]*>([^<]*)</span>\s*<span[^>]*>([^<]*)</span>', sec, re.S)[0]] \
        if re.search(r'score-area', sec) else [None, None]
    stats = {}
    for l, lab, r in re.findall(r'<div class="stat-left[^"]*">(.*?)</div>\s*<div class="stat-label[^"]*">([^<]*)</div>\s*<div class="stat-right[^"]*">(.*?)</div>', sec, re.S):
        stats[lab.strip()] = (re.sub(r"<[^>]+>", "", l).strip(), re.sub(r"<[^>]+>", "", r).strip())
    rec = {"id": i, "when": tabs[0] if tabs else None, "series": tabs[1] if len(tabs) > 1 else None,
           "group": tabs[2] if len(tabs) > 2 else None, "week": week[0] if week else None,
           "home": names[0] if names else None, "away": names[1] if len(names) > 1 else None,
           "hs": score[0], "as": score[1]}
    key = {"Average": "avg", "100+": "s100", "140+": "s140", "180s": "s180", "Checkouts": "co", "Checkout %": "co_pct",
           "High Checkout": "co_hi", "Ton+ Checkouts": "co_ton"}
    for lab, k in key.items():
        if lab in stats:
            l, r = stats[lab]
            rec[k + "_h"], rec[k + "_a"] = (l, r) if k == "co" else (num(l), num(r))
    if not isinstance(rec["hs"], int) or not isinstance(rec["as"], int) or not rec["when"] or "/" not in rec["when"]:
        return sec, None  # empty id ("Match Not Found")
    return sec, rec


def status():
    n = sum(1 for _ in open(OUT / "matches.jsonl", encoding="utf-8")) if (OUT / "matches.jsonl").exists() else 0
    d = len((OUT / "done.txt").read_text().split()) if (OUT / "done.txt").exists() else 0
    print(f"{n} matches parsed, {d} ids checked")


def main():
    if sys.argv[1:2] == ["status"]:
        return status()
    (OUT / "raw").mkdir(parents=True, exist_ok=True)
    done = set(map(int, (OUT / "done.txt").read_text().split())) if (OUT / "done.txt").exists() else set()
    last_found = max(done) if done else 22000
    hi = max(last_found + 300, 22200)
    todo = [i for i in range(1, hi) if i not in done]
    print(f"{len(todo)} ids to fetch (1..{hi - 1})", flush=True)
    found = 0
    with ThreadPoolExecutor(3) as ex, open(OUT / "matches.jsonl", "a", encoding="utf-8") as fm, open(OUT / "done.txt", "a") as fd:
        for k, (i, t) in enumerate(zip(todo, ex.map(get, todo)), 1):
            if t is None:
                continue  # network failure: retried next run
            sec, rec = parse(i, t)
            if rec:
                fm.write(json.dumps(rec) + "\n")
                with gzip.open(OUT / "raw" / f"{i // 1000}.jsonl.gz", "at", encoding="utf-8") as fr:
                    fr.write(json.dumps({"id": i, "html": sec}) + "\n")
                found += 1
            fd.write(f"{i}\n")
            if k % 500 == 0:
                fm.flush(); fd.flush()
                print(f"  {k}/{len(todo)} checked, {found} matches", flush=True)
    print(f"done: {found} matches saved", flush=True)


if __name__ == "__main__":
    main()
