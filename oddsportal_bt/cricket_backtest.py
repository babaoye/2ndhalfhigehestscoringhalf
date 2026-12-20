"""Cricket backtest (DATA_GAPS B6) on Cricsheet ball-by-ball (tracking/cricket/zips, free).

Only markets SportyBet prices SHORT (1.20-1.45), because Tier 1 needs ~82%+ legs at 1.20+:
  - "1st innings over N - <team> dismissal": No   (SportyBet ids 641/642, ~1.22-1.30)
  - "1st innings - <team> total run outs": Under 0.5   (668/669, ~1.35)
  - "Both teams to score X": Yes   (1131, X=140 ~1.30)
  - "1st innings - any player to score 50": Yes / No   (700)
Model = what was known BEFORE the match: rolling rates in the same competition (shrunk toward the format rate) and,
for runs, the batting team's and bowling team's recent 1st/2nd-innings totals (normal model, sd from history).
TRAIN = before 2025-01-01, TEST = 2025 onward. Results -> reports/gaps_calib.json (sport "cricket").
The Hundred (100-ball format) is left out of the over markets.

  python cricket_backtest.py
"""
import collections, datetime as dt, json, math, statistics as S, zipfile
from pathlib import Path

import gaps_backtest as G

HERE = Path(__file__).parent
Z = HERE.parent / "tracking" / "cricket" / "zips"
TEST = dt.datetime(2025, 1, 1)
Phi = lambda x: 0.5 * (1 + math.erf(x / math.sqrt(2)))


def load():
    out = []
    for f in sorted(Z.glob("*.zip")):
        comp = f.stem.replace("_json", "")
        z = zipfile.ZipFile(f)
        for n in z.namelist():
            if not n.endswith(".json"):
                continue
            try:
                d = json.loads(z.read(n))
            except ValueError:
                continue
            info = d.get("info") or {}
            fmt = info.get("match_type")
            if fmt not in ("T20", "ODI") or not d.get("innings") or (info.get("outcome") or {}).get("result") == "no result":
                continue
            inns = []
            for inn in d["innings"][:2]:
                if inn.get("super_over"):
                    continue
                overs = {}
                runs = ro = 0
                bat = collections.Counter()
                for o in inn.get("overs") or []:
                    w = 0
                    for b in o.get("deliveries") or []:
                        runs += b["runs"]["total"]
                        bat[b["batter"]] += b["runs"]["batter"]
                        for wk in b.get("wickets") or []:
                            w += 1
                            ro += wk.get("kind") == "run out"
                    overs[o["over"] + 1] = w
                inns.append({"team": inn.get("team"), "runs": runs, "overs": overs, "ro": ro, "fifty": max(bat.values(), default=0) >= 50,
                             "n_overs": len(inn.get("overs") or [])})
            if len(inns) < 1:
                continue
            out.append({"date": dt.datetime.fromisoformat(info["dates"][0]), "comp": comp, "fmt": fmt, "gender": info.get("gender", "male"),
                        "inns": inns})
    out.sort(key=lambda m: m["date"])
    return out


class Rate:
    """rolling success rate per key, shrunk toward a parent key (K pseudo-counts)."""
    def __init__(self, K=50, window=400):
        self.d = collections.defaultdict(lambda: collections.deque(maxlen=window)); self.K = K

    def get(self, key, parent):
        v, p = self.d[key], self.d[parent]
        if len(p) < 100:
            return None
        pr = sum(p) / len(p)
        return (sum(v) + self.K * pr) / (len(v) + self.K)

    def add(self, key, parent, x):
        self.d[key].append(x); self.d[parent].append(x)


def main():
    M = load()
    print(f"{len(M)} matches ({sum(m['date'] >= TEST for m in M)} in TEST, from 2025)")
    over_r, ro_r, fifty_r = Rate(), Rate(K=80), Rate(K=80)
    team_runs = collections.defaultdict(lambda: collections.deque(maxlen=10))   # (fmt, gender, team) -> runs scored
    team_conc = collections.defaultdict(lambda: collections.deque(maxlen=10))   # runs conceded
    resid = collections.defaultdict(lambda: collections.deque(maxlen=2000))     # (fmt, gender) -> model errors
    for m in M:
        part = "TEST" if m["date"] >= TEST else "train"
        fg = (m["fmt"], m["gender"])
        tag = f"{m['comp']}-{m['fmt']}-{m['gender']}"
        i1 = m["inns"][0]
        # --- per-over "no dismissal" in the 1st innings (overs 1-10 for T20, 1-10 for ODI)
        if m["comp"] != "hundred":
            for k in range(1, 11):
                if k not in i1["overs"] and i1["n_overs"] < k:
                    break  # innings ended before this over: SportyBet voids, skip
                w = i1["overs"].get(k, 0)
                p = over_r.get((tag, k), (fg, k))
                if p is not None:
                    G.rec("cricket", f"1st inns over {k} no dismissal ({m['fmt']})", 1 - p, w == 0, part, tag)
                    if k <= 6:
                        G.rec("cricket", f"1st inns overs 1-6 any: no dismissal in a given over ({m['fmt']})", 1 - p, w == 0, part, tag)
                over_r.add((tag, k), (fg, k), w > 0)
        # --- 1st innings team run outs Under 0.5
        p = ro_r.get(tag, fg)
        if p is not None:
            G.rec("cricket", f"1st inns team run outs Under 0.5 ({m['fmt']})", 1 - p, i1["ro"] == 0, part, tag)
        ro_r.add(tag, fg, i1["ro"] > 0)
        # --- 1st innings any player to score 50
        p = fifty_r.get(tag, fg)
        if p is not None:
            G.rec("cricket", f"1st inns any 50 Yes ({m['fmt']})", p, i1["fifty"], part, tag)
            G.rec("cricket", f"1st inns any 50 No ({m['fmt']})", 1 - p, not i1["fifty"], part, tag)
        fifty_r.add(tag, fg, i1["fifty"])
        # --- both teams to score X (needs both innings)
        if len(m["inns"]) == 2:
            t1, t2 = m["inns"][0]["team"], m["inns"][1]["team"]
            A, B = team_runs[(fg, t1)], team_runs[(fg, t2)]
            CA, CB = team_conc[(fg, t1)], team_conc[(fg, t2)]
            R = resid[fg]
            if len(A) >= 5 and len(B) >= 5 and len(CA) >= 5 and len(CB) >= 5 and len(R) >= 200:
                mu1 = (S.mean(A) + S.mean(CB)) / 2; mu2 = (S.mean(B) + S.mean(CA)) / 2
                sd = S.pstdev(R)
                lines = range(100, 201, 10) if m["fmt"] == "T20" else range(180, 301, 20)
                for X in lines:
                    p = (1 - Phi((X - 0.5 - mu1) / sd)) * (1 - Phi((X - 0.5 - mu2) / sd))
                    won = m["inns"][0]["runs"] >= X and m["inns"][1]["runs"] >= X
                    G.rec("cricket", f"both teams to score X Yes ({m['fmt']})", p, won, part, tag)
                R.append(m["inns"][0]["runs"] - mu1)
            elif len(A) >= 5 and len(CB) >= 5:
                R.append(m["inns"][0]["runs"] - (S.mean(A) + S.mean(CB)) / 2)
            for bt, bw, r in ((t1, t2, m["inns"][0]["runs"]), (t2, t1, m["inns"][1]["runs"])):
                team_runs[(fg, bt)].append(r); team_conc[(fg, bw)].append(r)
    G.report()


if __name__ == "__main__":
    main()
