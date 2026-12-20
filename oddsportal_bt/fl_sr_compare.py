"""Does Flashscore count football stats the same way as Sportradar (the feed SportyBet SETTLES on)?
Joins cached Sportradar matches (cache_sr: stats_team_lastx for kick-off + names, match_detailsextended for stats) to
flashscore.db by kick-off time (within 2h) + team-name similarity, then compares each stat, FT and 1st half.
A Flashscore-tested market is only trusted for Tier 1 if the two sources agree (mean diff ~0, same value in most games).

  python fl_sr_compare.py     -> prints + reports/fl_sr_compare.json
"""
import collections, difflib, glob, json, re, sqlite3, statistics as S, unicodedata
from pathlib import Path

HERE = Path(__file__).parent
# stat: (Sportradar FT key, Sportradar period key, Flashscore field)
KEYS = {"corners": ("124", "1634", "corners"), "sot": ("125", "shotsonperiod", "shots_on_target"),
        "throwins": ("122", "throwinsperiod", "throw_ins"), "offsides": ("123", "offsidesperiod", "offsides"),
        "fouls": ("129", "foulsperiod", "fouls")}


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\b(fc|cf|sc|ac|afc|sk|fk|bk|if|cd|ud|sd|rc|sv|vfb|vfl|tsg|ssc|as|us|calcio|club|de|da|del)\b", " ", s)
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def sim(a, b):
    a, b = norm(a), norm(b)
    return 1.0 if a and (a in b or b in a) else difflib.SequenceMatcher(None, a, b).ratio()


def main():
    meta = {}
    for f in glob.glob(str(HERE / "cache_sr" / "stats_team_lastx_*.json")):
        try:
            for m in json.load(open(f))["data"]["matches"]:
                meta[str(m["_id"])] = (m["time"]["uts"], m["teams"]["home"].get("name"), m["teams"]["away"].get("name"))
        except Exception:
            pass
    det = {}
    for f in glob.glob(str(HERE / "cache_sr" / "match_detailsextended_*.json")):
        mid = re.findall(r"(\d+)\.json$", f)[0]
        if mid in meta:
            det[mid] = (json.load(open(f)).get("data") or {}).get("values") or {}
    print(f"{len(det)} Sportradar matches with stats + kick-off info")
    c = sqlite3.connect(f"file:{HERE / 'flashscore.db'}?mode=ro", uri=True)
    fs = collections.defaultdict(list)
    for ts, h, a, hf, af, h1, a1 in c.execute("select timestamp, home_team, away_team, home_ft_json, away_ft_json, home_1h_json, away_1h_json "
                                               "from fs_matches where home_ft_json is not null"):
        fs[ts // 7200].append((ts, h, a, json.loads(hf), json.loads(af), json.loads(h1) if h1 else None, json.loads(a1) if a1 else None))
    diffs = collections.defaultdict(list)
    joined = 0
    for mid, v in det.items():
        uts, hn, an = meta[mid]
        cand = [g for k in (uts // 7200 - 1, uts // 7200, uts // 7200 + 1) for g in fs.get(k, []) if abs(g[0] - uts) <= 7200]
        best = max(cand, key=lambda g: sim(hn, g[1]) + sim(an, g[2]), default=None)
        if not best or sim(hn, best[1]) < 0.6 or sim(an, best[2]) < 0.6:
            continue
        joined += 1
        _, _, _, hf, af, h1, a1 = best
        for st, (k, kp, fld) in KEYS.items():
            if k in v and hf.get(fld) is not None and af.get(fld) is not None:
                diffs[(st, "ft")] += [v[k]["value"]["home"] - hf[fld], v[k]["value"]["away"] - af[fld]]
            pv = (v.get(kp) or {}).get("value")
            if pv and h1 and a1:
                try:
                    srh = [int(str(pv[s]).split("/")[0]) for s in ("home", "away")]
                except Exception:
                    continue
                fv = [(h1.get(fld) if h1.get(fld) is not None else (0 if fld == "yellow_cards" else None)), a1.get(fld)]
                if None not in fv:
                    diffs[(st, "h1")] += [srh[0] - fv[0], srh[1] - fv[1]]
    print(f"{joined} matches joined to Flashscore\n")
    out = {}
    print(f"{'stat':10} {'per':3} {'n':>5}  mean diff (SR - FS)   same   within 1   within 2")
    for (st, per), d in sorted(diffs.items()):
        n = len(d)
        r = {"n": n, "mean": S.mean(d), "same": sum(x == 0 for x in d) / n, "w1": sum(abs(x) <= 1 for x in d) / n, "w2": sum(abs(x) <= 2 for x in d) / n}
        out[f"{st}/{per}"] = r
        print(f"{st:10} {per:3} {n:5}  {r['mean']:+.2f}               {r['same']:5.0%}  {r['w1']:7.0%}  {r['w2']:8.0%}")
    (HERE / "reports" / "fl_sr_compare.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
