"""Backtest NBA player milestones ("Player X 13+ points") from StatsInsider pre-game projections.

Data: ../tracking/statsinsider/NBA_*.json.gz (si_collect.py). For every projected player who appears in the real box
score (not in it = did not play = SportyBet voids the bet, so excluded), for every milestone k (integer):
    r = k / projection, hit = actual >= k.
Bins by stat (points / rebounds / assists), projection size and r (width 0.05). TRAIN = seasons 2022-2024,
TEST = 2025-2026. Writes reports/si_props_calib.json; printout reports/si_props_bt_out.txt.

    python si_props_bt.py
"""
import glob, gzip, json, re
from collections import defaultdict
from pathlib import Path

DIR = Path(__file__).parent.parent / "tracking" / "statsinsider"
STATS = ("points", "rebounds", "assists")


def key(fn, ln):
    return re.sub(r"[^a-z]", "", f"{fn}{ln}".lower())


def size(stat, p):
    if stat == "points":
        return "pts<12" if p < 12 else "pts12-20" if p < 20 else "pts20+"
    return "lo<5" if p < 5 else "mid5-8" if p < 8 else "hi8+"


def main():
    R = defaultdict(lambda: [0, 0, 0, 0])  # n_train, hit_train, n_test, hit_test
    games = players = 0
    for f in glob.glob(str(DIR / "NBA_*.json.gz")):
        season = int(Path(f).name.split("_")[1])
        test = season >= 2025
        for m in json.loads(gzip.decompress(open(f, "rb").read())):
            live = (m.get("LiveData") or {})
            pre = (m.get("PreData") or {})
            if not live.get("alreadyOver") or not (live.get("boxScore") and pre.get("projectedBoxScore")):
                continue
            games += 1
            for side in ("home", "away"):
                act = {key(p["first_name"], p["last_name"]): p for p in live["boxScore"].get(side) or []}
                for p in pre["projectedBoxScore"].get(side) or []:
                    a = act.get(key(p["first_name"], p["last_name"]))
                    if not a:
                        continue
                    players += 1
                    for st in STATS:
                        proj, real = p.get(st), a.get(st)
                        if not proj or real is None or proj < 1:
                            continue
                        for k in range(1, int(proj * 1.3) + 1):
                            r = k / proj
                            if r < 0.30:
                                continue
                            b = round(0.05 * int(r / 0.05), 2)
                            x = R[(st, size(st, proj), b)]
                            x[2 if test else 0] += 1
                            x[3 if test else 1] += real >= k
    lines = [f"{games} games, {players} projected player-games found in box scores"]
    out = {}
    for st in STATS:
        for sz in sorted({k[1] for k in R if k[0] == st}):
            lines.append(f"\n== {st} {sz}  (milestone / projection -> real hit rate)")
            for b in sorted({k[2] for k in R if k[0] == st and k[1] == sz}):
                x = R[(st, sz, b)]
                if x[0] + x[2] < 100:
                    continue
                tr = x[1] / x[0] if x[0] else None
                te = x[3] / x[2] if x[2] else None
                lines.append(f"  r {b:.2f}-{b + .05:.2f}: TRAIN {tr:.1%} (n={x[0]})  TEST " + (f"{te:.1%} (n={x[2]})" if te is not None else "-")
                             if tr is not None else f"  r {b:.2f}: TEST {te:.1%} (n={x[2]})")
                out[f"{st}|{sz}|{b:.2f}"] = {"n_train": x[0], "train": tr, "n_test": x[2], "test": te}
    txt = "\n".join(lines)
    print(txt)
    Path("reports/si_props_bt_out.txt").write_text(txt, encoding="utf-8")
    json.dump(out, open("reports/si_props_calib.json", "w"), indent=1)


if __name__ == "__main__":
    main()
