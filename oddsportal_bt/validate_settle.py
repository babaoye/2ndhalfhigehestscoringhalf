"""Check sr_settle.py against SportyBet's own settlements: every settled football/basketball leg (mixed tickets too) in tracking/picks_log.csv is
settled again from Sportradar docs and compared with SportyBet's WON/LOST.

  python validate_settle.py          prints agreement per market and every disagreement
Sportradar docs are cached in tracking/sportradar_results/validate_cache/{matchid}.json.
"""
import collections, csv, json, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from book_favs import http
from sr_settle import state_for, settle_any

HERE = Path(__file__).parent
LOG = HERE.parent / "tracking" / "picks_log.csv"
CACHE = HERE.parent / "tracking" / "sportradar_results" / "validate_cache"
SR = "https://stats.fn.sportradar.com/sportybet/en/Europe:Berlin/gismo/"


def docs(mid):
    f = CACHE / f"{mid}.json"
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    out = {}
    for ep in ("match_info", "match_timeline", "match_detailsextended"):
        try:
            d = http(f"{SR}{ep}/{mid}")["doc"][0]
            out[ep] = None if d.get("event") == "exception" else d.get("data")
        except Exception:
            out[ep] = None
    f.write_text(json.dumps(out), encoding="utf-8")
    return out


def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    rows = [r for r in csv.DictReader(open(LOG, encoding="utf-8"))
            if r["sport"] in ("football", "basketball", "mixed") and r["result"] in ("WON", "LOST") and r.get("eventId", "").startswith("sr:match:")
            and r.get("marketId")]
    mids = sorted({r["eventId"].split(":")[-1] for r in rows})
    with ThreadPoolExecutor(4) as ex:
        got = dict(zip(mids, ex.map(docs, mids)))
    agree, cnt, bad = collections.Counter(), collections.Counter(), []
    for r in rows:
        d = got[r["eventId"].split(":")[-1]]
        sport = (((d.get("match_info") or {}).get("sport") or {}).get("name") or "").lower().replace("soccer", "football")
        if sport not in ("football", "basketball"):
            continue
        st = state_for(sport, d.get("match_info"), d.get("match_timeline"), d.get("match_detailsextended"))
        teams = ((d.get("match_info") or {}).get("match") or {}).get("teams") or {}
        home, away = (teams.get("home") or {}).get("name"), (teams.get("away") or {}).get("name")
        pick = r["pick"]
        desc = pick.rsplit(" - ", 1)[-1] if " - " in pick else pick
        res = settle_any(sport, r["marketId"], r["specifier"], desc, st, home, away)
        key = sport[:4] + " " + r["marketId"] + " " + pick.rsplit(" - ", 1)[0][:40]
        cnt[key] += 1
        if res is None:
            agree[(key, "unknown")] += 1
            continue
        mine = "WON" if res in ("W", "HW") else "LOST" if res in ("L", "HL") else "VOID"
        ok = mine == r["result"]
        agree[(key, "ok" if ok else "BAD")] += 1
        if not ok:
            stats = (st or {}).get("stats", {})
            bad.append((r["game"], pick, r["specifier"], r["result"], mine, (st or {}).get("ft"), (st or {}).get("p1"),
                        {k: v for k, v in stats.items() if k in ("corners", "sot", "shots", "fouls", "offsides", "goalkicks", "throwins")}))
    tot_ok = sum(v for (k, s), v in agree.items() if s == "ok")
    tot_bad = sum(v for (k, s), v in agree.items() if s == "BAD")
    tot_unk = sum(v for (k, s), v in agree.items() if s == "unknown")
    print(f"football legs {len(rows)}: agree {tot_ok}, disagree {tot_bad}, unknown {tot_unk}"
          f"  -> agreement {tot_ok / max(1, tot_ok + tot_bad):.1%}")
    for key in sorted(cnt, key=lambda k: -cnt[k]):
        print(f"  {key:48s} n={cnt[key]:4d} ok={agree[(key, 'ok')]:4d} bad={agree[(key, 'BAD')]:3d} unknown={agree[(key, 'unknown')]:3d}")
    print("\nDISAGREEMENTS")
    for b in bad:
        print(" ", b)


if __name__ == "__main__":
    main()
