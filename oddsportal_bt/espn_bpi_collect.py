"""Collect ESPN's PRE-GAME win probability (Matchup Predictor / BPI) for finished games, for backtesting.

Free public JSON, no login: site.api.espn.com scoreboard (games + final scores) and sports.core.api.espn.com
.../competitions/{id}/predictor (keeps the pre-game gameProjection after the game ends).
Writes ../tracking/espn_bpi/{league}.jsonl, one finished game per line; resumable (skips ids already saved).

    python espn_bpi_collect.py nba 2023-10-20 2026-12-21
    python espn_bpi_collect.py mens-college-basketball 2025-11-01 2026-12-21
"""
import datetime as dt, json, ssl, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import certifi

CTX = ssl.create_default_context(cafile=certifi.where())
OUT = Path(__file__).parent.parent / "tracking" / "espn_bpi"


def g(u):
    for i in range(4):
        try:
            return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), context=CTX, timeout=30).read())
        except Exception:
            time.sleep(2 + 3 * i)
    return None


def stat(team, name):
    for s in (team or {}).get("statistics") or []:
        if (s.get("name") or "").lower() == name:
            return s.get("value")
    return None


def main():
    lg, d0, d1 = sys.argv[1], dt.date.fromisoformat(sys.argv[2]), dt.date.fromisoformat(sys.argv[3])
    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / f"{lg}.jsonl"
    have = {json.loads(l)["id"] for l in f.open(encoding="utf-8")} if f.exists() else set()
    grp = "&groups=50" if "college" in lg else ""
    days = [d0 + dt.timedelta(days=i) for i in range((d1 - d0).days + 1)]

    def day(d):
        s = g(f"https://site.api.espn.com/apis/site/v2/sports/basketball/{lg}/scoreboard?dates={d:%Y%m%d}&limit=400{grp}") or {}
        out = []
        for e in s.get("events") or []:
            c = e["competitions"][0]
            if e["id"] in have or not c["status"]["type"].get("completed"):
                continue
            t = {x["homeAway"]: x for x in c["competitors"]}
            out.append({"id": e["id"], "date": e["date"], "home": t["home"]["team"]["displayName"], "away": t["away"]["team"]["displayName"],
                        "hs": int(t["home"]["score"]), "as": int(t["away"]["score"]), "neutral": c.get("neutralSite", False)})
        return out

    with ThreadPoolExecutor(6) as ex:
        games = [x for lst in ex.map(day, days) for x in lst]
    print(f"{lg}: {len(games)} new finished games in {len(days)} days", flush=True)

    def pred(x):
        p = g(f"https://sports.core.api.espn.com/v2/sports/basketball/leagues/{lg}/events/{x['id']}/competitions/{x['id']}/predictor")
        if p:
            ph, pa = stat(p.get("homeTeam"), "gameprojection"), stat(p.get("awayTeam"), "gameprojection")
            x["p_home"] = ph if ph is not None else (100 - pa if pa is not None else None)
            x["pred_modified"] = p.get("lastModified")
        return x

    n = 0
    with ThreadPoolExecutor(6) as ex, f.open("a", encoding="utf-8") as fo:
        for x in ex.map(pred, games):
            if x.get("p_home") is not None:
                fo.write(json.dumps(x) + "\n"); n += 1
    print(f"{lg}: saved {n} games with a pre-game prediction -> {f}", flush=True)


if __name__ == "__main__":
    main()
