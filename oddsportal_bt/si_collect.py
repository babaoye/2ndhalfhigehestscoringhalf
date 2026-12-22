"""Collect StatsInsider round data (one round = one day): pre-game predictions incl. projected player box scores,
bet365 odds, and LiveData (quarter scores + real box score). Open JSON, no login.

    python si_collect.py NBA 2022 2026        -> ../tracking/statsinsider/NBA_{season}_{round}.json.gz
Resumable: a saved round whose games are all finished is not fetched again. Stops a season after 8 empty rounds.
"""
import gzip, json, sys, time, urllib.request
from pathlib import Path

OUT = Path(__file__).parent.parent / "tracking" / "statsinsider"
URL = "https://levy-edge.statsinsider.com.au/round/matches?Sport={}&Season={}&Round={}"


def get(sport, season, rnd):
    for i in range(4):
        try:
            r = urllib.request.urlopen(urllib.request.Request(URL.format(sport, season, rnd), headers={"User-Agent": "Mozilla/5.0"}), timeout=60)
            d = json.loads(r.read())
            return d if isinstance(d, list) else []
        except Exception:
            time.sleep(3 + 5 * i)
    return None


def main():
    sport, s0, s1 = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    OUT.mkdir(parents=True, exist_ok=True)
    for season in range(s0, s1 + 1):
        empty, rnd, n = 0, 0, 0
        while empty < 8 and rnd < 400:
            rnd += 1
            f = OUT / f"{sport}_{season}_{rnd}.json.gz"
            if f.exists():
                old = json.loads(gzip.decompress(f.read_bytes()))
                if old and all((m.get("LiveData") or {}).get("alreadyOver") for m in old):
                    empty = 0; continue
            d = get(sport, season, rnd)
            time.sleep(0.4)
            if not d:
                empty += 1; continue
            empty = 0; n += len(d)
            f.write_bytes(gzip.compress(json.dumps(d).encode()))
        print(f"{sport} {season}: rounds to {rnd - empty}, {n} games fetched", flush=True)


if __name__ == "__main__":
    main()
