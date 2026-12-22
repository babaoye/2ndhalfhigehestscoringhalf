"""Cricket (T20): the SportyBet markets still untested on 22 Dec 2026, from Cricsheet ball-by-ball (tracking/cricket/zips).

Short-priced on SportyBet today (BBL, read live):
  662  "1st innings - <player> to score 50": No at 1.08-1.32
  695  Total ducks Over 0.5 at ~1.42 (and Under)
  816/817 <team> 1st dismissal method: "Fielder catch" at ~1.37-1.47
  668/669 <team> total run outs Under 0.5 at ~1.30-1.40 (re-checked here per competition)
  1229/1230 <team> overs 0-6 / 0-8 / 0-10 total: alt pair, main line +-5 runs at ~1.45 each
Model (pre-match only):
  rates (ducks, catch, run outs) = rolling share in the same competition over the previous 150 matches.
  player 50 = the player's own 50+ rate over his last 40 T20 innings in the XI (all comps), shrunk to 0.10 with 10
    pseudo-innings. Only innings the player actually batted are used (SportyBet's help page does not say how a
    player who does not bat is settled; checked 22 Dec), so the 50+ rate is per innings batted.
  powerplay = team's rolling mean of the same window in the same competition (last 12 innings) +- 5 runs, sd from history.
TRAIN < 2025-01-01, TEST 2025+. Bands of 0.025 from 0.70. Pass: every band >= bar with n >= 200 and TEST pooled >= bar.

  python cricket_more_bt.py  -> reports/cricket_more_calib.json, reports/cricket_more_bt_out.txt
"""
import collections, datetime as dt, json, math, statistics as S, zipfile
from pathlib import Path

HERE = Path(__file__).parent
Z = HERE.parent / "tracking" / "cricket" / "zips"
TEST = dt.datetime(2025, 1, 1)
Phi = lambda x: 0.5 * (1 + math.erf(x / math.sqrt(2)))
RES = collections.defaultdict(lambda: [0, 0, 0, 0])
COMPRES = collections.defaultdict(lambda: [0, 0])


def band(p):
    return f"{math.floor(p * 40) / 40:.3f}"


def rec(k, p, won, test, comp):
    if p < 0.70 or p >= 1:
        return
    r = RES[(k, band(p))]
    r[0] += won; r[1] += 1
    if test:
        r[2] += won; r[3] += 1
    if p >= .80:
        COMPRES[(k, comp)][0] += won; COMPRES[(k, comp)][1] += 1


def load():
    out = []
    for f in sorted(Z.glob("*.zip")):
        comp = f.stem.replace("_json", "")
        if comp in ("odi", "hundred"):
            continue
        z = zipfile.ZipFile(f)
        for n in z.namelist():
            if not n.endswith(".json"):
                continue
            try:
                d = json.loads(z.read(n))
            except ValueError:
                continue
            info = d.get("info") or {}
            if info.get("match_type") not in ("T20", "IT20") or info.get("gender", "male") != "male":
                continue
            if (info.get("outcome") or {}).get("result") == "no result" or (info.get("overs") or 20) != 20:
                continue
            inns = []
            for inn in (d.get("innings") or [])[:2]:
                if inn.get("super_over"):
                    continue
                pp = {6: 0, 8: 0, 10: 0}
                bat = collections.Counter(); ro = 0; first = None; ducks = 0; nb = 0
                for o in inn.get("overs") or []:
                    for b in o.get("deliveries") or []:
                        for k in pp:
                            if o["over"] < k:
                                pp[k] += b["runs"]["total"]
                        bat[b["batter"]] += b["runs"]["batter"]
                        for wk in b.get("wickets") or []:
                            kind = wk.get("kind")
                            if first is None:
                                first = kind
                            ro += kind == "run out"
                            if bat[wk.get("player_out")] == 0 and kind not in ("retired hurt", "retired not out"):
                                ducks += 1
                    nb = o["over"] + 1
                inns.append({"team": inn.get("team"), "pp": pp, "ro": ro, "first": first, "ducks": ducks, "bat": dict(bat),
                             "overs": nb})
            if len(inns) != 2:
                continue
            xi = info.get("players") or {}
            out.append({"date": dt.datetime.fromisoformat(info["dates"][0]), "comp": comp, "inns": inns, "xi": xi})
    out.sort(key=lambda m: m["date"])
    return out


def run(M):
    hist = collections.defaultdict(lambda: collections.deque(maxlen=150))  # (comp, what) -> outcomes
    pph = collections.defaultdict(lambda: collections.deque(maxlen=12))    # (comp, team, k) -> pp runs
    ppres = collections.defaultdict(lambda: collections.deque(maxlen=600))  # (comp, k) -> residuals
    pl = collections.defaultdict(lambda: collections.deque(maxlen=40))      # player -> 50+ (0/1)
    for m in M:
        c, test = m["comp"], m["date"] >= TEST
        # ---- predictions
        def rate(w):
            h = hist[(c, w)]
            return sum(h) / len(h) if len(h) >= 60 else None
        p = rate("duck")
        if p is not None:
            won = sum(i["ducks"] for i in m["inns"]) >= 1
            rec("total ducks Over 0.5", p, won, test, c); rec("total ducks Under 0.5", 1 - p, not won, test, c)
        for i in m["inns"]:
            p = rate("catch")
            if p is not None and i["first"] is not None:
                rec("1st dismissal caught", p, i["first"] == "caught", test, c)
                rec("1st dismissal not caught", 1 - p, i["first"] != "caught", test, c)
            p = rate("ro0")
            if p is not None:
                rec("team run outs Under 0.5", p, i["ro"] == 0, test, c)
                rec("team run outs Over 0.5", 1 - p, i["ro"] >= 1, test, c)
            for k in (6, 8, 10):
                h, r = pph[(c, i["team"], k)], ppres[(c, k)]
                if len(h) >= 6 and len(r) >= 100 and i["overs"] >= k:
                    mu, sd = S.mean(h), S.pstdev(r)
                    main = round(mu) + 0.5
                    for off in (5, 10):
                        po = 1 - Phi((main - off - mu) / sd)
                        rec(f"pp{k} Over main-{off}", po, i["pp"][k] > main - off, test, c)
                        pu = Phi((main + off - mu) / sd)
                        rec(f"pp{k} Under main+{off}", pu, i["pp"][k] < main + off, test, c)
            # player 50 No
            for pname in m["xi"].get(i["team"], []):
                h = pl[pname]
                if len(h) >= 10 and pname in i["bat"]:  # only innings he batted (conservative: DNB rule unverified)
                    r50 = (sum(h) + 1.0) / (len(h) + 10)
                    rec("player 50 No", 1 - r50, i["bat"].get(pname, 0) < 50, test, c)
        # ---- update
        hist[(c, "duck")].append(int(sum(i["ducks"] for i in m["inns"]) >= 1))
        for i in m["inns"]:
            if i["first"] is not None:
                hist[(c, "catch")].append(int(i["first"] == "caught"))
            hist[(c, "ro0")].append(int(i["ro"] == 0))
            for k in (6, 8, 10):
                if i["overs"] >= k:
                    h = pph[(c, i["team"], k)]
                    if len(h) >= 6:
                        ppres[(c, k)].append(i["pp"][k] - S.mean(h))
                    h.append(i["pp"][k])
            for pname in m["xi"].get(i["team"], []):
                if pname in i["bat"]:
                    pl[pname].append(int(i["bat"][pname] >= 50))


def verdict(bands):
    out = {}
    for tier, bar in (("T1", .82), ("T2", .78)):
        out[tier] = None
        for start, _ in bands:
            sel = [(b, v) for b, v in bands if b >= start]
            if any(v[1] < 200 or v[0] / v[1] < bar for _, v in sel):
                continue
            tw, tn = sum(v[2] for _, v in sel), sum(v[3] for _, v in sel)
            if tn >= 100 and tw / tn >= bar:
                out[tier] = start
                break
    return out


def report():
    J, lines = {"markets": {}, "comps": {}}, []
    for k in sorted({k for k, _ in RES}):
        bands = sorted((b, v) for (kk, b), v in RES.items() if kk == k)
        v = verdict(bands)
        J["markets"][k] = {"T1_from": v["T1"], "T2_from": v["T2"],
                           "bands": {b: {"won": x[0], "n": x[1], "test_won": x[2], "test_n": x[3]} for b, x in bands}}
        lines.append(f"\n{k}: " + (f"TIER1 from {v['T1']}" if v["T1"] else f"TIER2 from {v['T2']}" if v["T2"] else "fail"))
        for b, x in bands:
            lines.append(f"   {b} n={x[1]:6} won {x[0] / x[1]:6.1%}  TEST n={x[3]:5} {x[2] / max(1, x[3]):6.1%}")
    lines.append("\nBy competition, model >= 0.80:")
    for (k, c), (w, n) in sorted(COMPRES.items()):
        J["comps"][f"{k} @ {c}"] = [w, n]
        lines.append(f"   {k:28} {c:6} n={n:6} {w / n:6.1%}")
    (HERE / "reports" / "cricket_more_calib.json").write_text(json.dumps(J, indent=1))
    txt = "\n".join(lines)
    (HERE / "reports" / "cricket_more_bt_out.txt").write_text(txt, encoding="utf-8")
    print(txt)


if __name__ == "__main__":
    M = load()
    print(len(M), "T20 matches (male, 20 overs)", collections.Counter(m["comp"] for m in M))
    # raw base rates, BBL 2023+
    B = [m for m in M if m["comp"] == "bbl" and m["date"].year >= 2023]
    if B:
        inn = [i for m in B for i in m["inns"]]
        print(f"BBL 2023+ {len(B)} matches: >=1 duck {sum(sum(i['ducks'] for i in m['inns']) >= 1 for m in B) / len(B):.3f}, "
              f"1st dismissal caught {sum(i['first'] == 'caught' for i in inn) / len(inn):.3f}, "
              f"team run outs 0 {sum(i['ro'] == 0 for i in inn) / len(inn):.3f}")
    run(M)
    report()
