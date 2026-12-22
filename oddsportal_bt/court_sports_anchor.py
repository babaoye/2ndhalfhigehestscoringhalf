"""Selection test for the court-sports models: do the legs the LIVE picker would take (our chance 0-15 points ABOVE
the bookmaker's, bookmaker chance <= 0.80 i.e. price >= ~1.20) still win at the backtest band rate?

court_sports_backtest.py proves the models are honest over ALL games. The live picker only takes games where the
bookmaker disagrees with us, and the bookmaker is usually the better forecaster, so this is the real test.

Market chance = OddsPortal closing consensus (median of de-vigged books, op_backtest.db), joined to the Flashscore
game (same competition path, start within 36 h, both team names similar). Our chance = the walk-forward prediction
from court_sports_backtest.py (same engine, same fitted numbers from reports/court_sports_calib.json).
  basketball: Winner incl. OT (home/away book, bt=3), alternative totals and handicaps incl. OT: the SportyBet-style
              ladder (main line +-1..14) priced from the market's main line with our residual shape.
  volleyball / handball: OddsPortal has only ONE book's closing price and it looks partly in-play
              (tracking/TESTED_MARKETS.md). In-play contamination makes the market look better than it was before
              the game, so this check is conservative for us (it can only make our selected legs look worse).
Writes the "anchor" section of reports/court_sports_calib.json.

  python court_sports_anchor.py
"""
from __future__ import annotations

import collections
import difflib
import json
import re
import sqlite3
import statistics as S
import unicodedata

import court_sports_backtest as B

OPDB = B.HERE / "op_backtest.db"


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]", " ", s).strip()


def sim(a, b):
    return difflib.SequenceMatcher(None, norm(a), norm(b)).ratio()


def fair(v):
    if len(v) == 2:
        a, b = 1 / v[0], 1 / v[1]
        return [a / (a + b), b / (a + b)]
    a, b, c = (1 / x for x in v[:3])
    t = a + b + c
    return [a / t, b / t, c / t]


def consensus(close):
    d = json.loads(close or "{}")
    fs = [fair(v) for v in d.values() if v and len(v) in (2, 3) and all(x and x > 1 for x in v)]
    fs = [f for f in fs if len(f) == len(fs[0])] if fs else fs
    if not fs:
        return None, 0
    return [S.median(f[i] for f in fs) for i in range(len(fs[0]))], len(fs)


def match_games(sport, G):
    """OddsPortal eid -> Flashscore game"""
    by = collections.defaultdict(list)
    for g in G:
        by[(g["comp"], g["ts"] // 86400)].append(g)
    c = sqlite3.connect(f"file:{OPDB}?mode=ro", uri=True)
    out = {}
    for eid, lg, ts, h, a in c.execute("select eid, league_url, ts, home, away from matches where sport=?", (sport,)):
        best = None
        for g in (x for dd in (-1, 0, 1) for x in by.get((lg, ts // 86400 + dd), ())):
            if abs(g["ts"] - ts) <= 36 * 3600:
                s = min(sim(h, g["hn"]), sim(a, g["an"]))
                if s >= 0.6 and (not best or s > best[0]):
                    best = (s, g)
        if best:
            out[eid] = best[1]
    return out, c


class Acc:
    def __init__(self):
        self.d = collections.defaultdict(lambda: {b: [0, 0, 0.0, 0.0] for b in B.BANDS})
        self.t = collections.defaultdict(lambda: {b: [0, 0] for b in B.BANDS})

    def add(self, m, p, pm, won, test):
        b = B.band(p)
        x = self.d[m][b]
        x[0] += won; x[1] += 1; x[2] += p; x[3] += pm
        if test:
            self.t[m][b][0] += won; self.t[m][b][1] += 1

    def out(self):
        res = {}
        for m, D in self.d.items():
            res[m] = {"all": {b: [v[0], v[1]] for b, v in D.items()},
                      "avg_model": {b: round(v[2] / v[1], 4) for b, v in D.items() if v[1]},
                      "avg_market": {b: round(v[3] / v[1], 4) for b, v in D.items() if v[1]},
                      "test": {b: v for b, v in self.t[m].items()}}
            res[m]["tier1_from"] = (B.threshold(res[m]["all"], res[m]["test"], .82) or [None])[0]
            res[m]["tier2_from"] = (B.threshold(res[m]["all"], res[m]["test"], .78) or [None])[0]
        return res


def ok(p, pm):
    return p >= 0.70 and 0 <= p - pm <= 0.15 and pm <= 0.80


def basketball(cal):
    G = B.load("basketball")
    r = cal["basketball"]
    QQ = {k: B.Q(v) for k, v in r["fit"].items()}
    rows, _ = B.run_points("basketball", G, r["k"], r["train_end"])
    P = {g["id"]: p for g, p in rows}
    M, c = match_games("basketball", G)
    print(f"basketball: {len(M)} OddsPortal games joined to Flashscore, {sum(1 for g in M.values() if g['id'] in P)} rated")
    A = Acc()
    n_used = collections.Counter()
    for eid, g in M.items():
        if g["id"] not in P:
            continue
        mh, ma, sT, sM = P[g["id"]]
        pt, pm = mh + ma, mh - ma
        test = g["ts"] >= r["train_end"]
        tot, mar = g["fh"] + g["fa"], g["fh"] - g["fa"]
        lines = collections.defaultdict(dict)
        for bt, line, close in c.execute("select bt, line, close from odds where eid=? and scope=1 and bt in (2,3,5)", (eid,)):
            f, nb = consensus(close)
            if f and nb >= 2:
                lines[bt][line] = f
        if 3 in lines and 0.0 in lines[3]:
            fh_ = lines[3][0.0][0]
            ph = 1 - QQ["mar_fin"].F((0 - pm) / sM)
            for side, p, mk, won in (("home", ph, fh_, mar > 0), ("away", 1 - ph, 1 - fh_, mar < 0)):
                if ok(p, mk):
                    A.add(f"winner incl OT {side}", p, mk, won, test); n_used["winner"] += 1
        for bt, key, pred, sd, val, name in ((2, "tot_fin", pt, sT, tot, "total incl OT"),
                                             (5, "mar_fin", pm, sM, mar, "handicap incl OT")):
            if bt not in lines:
                continue
            # main line = fair chance closest to 0.5; bt 5 line is the HOME handicap: home covers if margin > -line
            L0, f0 = min(lines[bt].items(), key=lambda kv: abs(kv[1][0] - 0.5))
            thr0 = L0 if bt == 2 else -L0
            z0 = B.Q(r["fit"][key]).inv(1 - f0[0])
            mkt_mean = thr0 - sd * z0
            ladder = [B.half(thr0) + d for d in range(-14, 15)]
            best = {}
            for L in ladder:
                p_over = B.line_p(QQ, key, pred, sd, L)
                m_over = B.line_p(QQ, key, mkt_mean, sd, L)
                for side, p, mk, won in (("over", p_over, m_over, val > L), ("under", 1 - p_over, 1 - m_over, val < L)):
                    if not ok(p, mk):
                        continue
                    if bt == 2:
                        m = f"{name} {side}"
                    else:
                        backed = -L if side == "over" else L      # handicap of the backed team
                        m = f"{name} {'plus' if backed > 0 else 'minus'}"
                    b = B.band(p)
                    mid = {"0.70": .725, "0.75": .775, "0.80": .825, "0.85": .875, "0.90+": .925}[b]
                    k2 = (m, side, b)
                    if k2 not in best or abs(p - mid) < abs(best[k2][0] - mid):
                        best[k2] = (p, mk, won)
            for (m, side, b), (p, mk, won) in best.items():
                A.add(m, p, mk, won, test); n_used[m] += 1
    print("  legs:", dict(n_used))
    return A.out()


def volleyball(cal):
    G = B.load("volleyball")
    r = cal["volleyball"]
    E = B.Sets(r["k"])
    Pq = {}
    for g in G:
        q = E.predict(g["comp"], g["season"], g["h"], g["a"])
        if q is not None:
            Pq[g["id"]] = q
        E.update(g["comp"], g["season"], g["h"], g["a"], g["P"])
    M, c = match_games("volleyball", G)
    print(f"volleyball: {len(M)} joined, {sum(1 for g in M.values() if g['id'] in Pq)} rated")
    A = Acc()
    for eid, g in M.items():
        if g["id"] not in Pq:
            continue
        row = c.execute("select close from odds where eid=? and bt=3", (eid,)).fetchone()
        f, nb = consensus(row[0]) if row else (None, 0)
        if not f:
            continue
        raw = B.vb_raw(Pq[g["id"]])
        test = g["ts"] >= r["train_end"]
        for side, mk in (("home", f[0]), ("away", f[1])):
            m = f"winner {side}"
            p = B.calmap_apply(r["cal"][m], raw[m])
            if ok(p, mk):
                A.add(m, p, mk, B.vb_won(m, g["hs"], g["as_"], g["P"]), test)
    return A.out()


def handball(cal):
    G = B.load("handball")
    r = cal["handball"]
    QQ = {k: B.Q(v) for k, v in r["fit"].items()}
    rows, _ = B.run_points("handball", G, r["k"], r["train_end"])
    P = {g["id"]: p for g, p in rows}
    M, c = match_games("handball", G)
    print(f"handball: {len(M)} joined, {sum(1 for g in M.values() if g['id'] in P)} rated")
    A = Acc()
    for eid, g in M.items():
        if g["id"] not in P:
            continue
        row = c.execute("select close from odds where eid=? and bt=1", (eid,)).fetchone()
        f, nb = consensus(row[0]) if row else (None, 0)
        if not f or len(f) != 3:
            continue
        mh, ma, sT, sM = P[g["id"]]
        mk = B.markets_points("handball", QQ, mh - ma, mh + ma, sT, sM)
        d = g["rh"] - g["ra"]
        mkt = {"1X2 home": f[0], "1X2 draw": f[1], "1X2 away": f[2], "DC 1X": f[0] + f[1], "DC X2": f[1] + f[2],
               "DC 12": f[0] + f[2]}
        won = {"1X2 home": d > 0, "1X2 away": d < 0, "1X2 draw": d == 0, "DC 1X": d >= 0, "DC X2": d <= 0, "DC 12": d != 0}
        test = g["ts"] >= r["train_end"]
        for m, p in mk.items():
            if m in mkt and ok(p, mkt[m]):
                A.add(m, p, mkt[m], won[m], test)
    return A.out()


def main():
    cal = json.loads(B.OUT.read_text())
    res = {"basketball": basketball(cal), "volleyball": volleyball(cal), "handball": handball(cal)}
    for sport, R in res.items():
        for m, v in sorted(R.items()):
            cells = " ".join(f"{b}:{v['all'][b][0] / v['all'][b][1]:.3f}/{v['all'][b][1]}(mkt {v['avg_market'][b]:.2f})"
                             if v['all'][b][1] else f"{b}:-" for b in B.BANDS)
            print(f"  {sport[:4]} {m:26} T1 {v['tier1_from']} T2 {v['tier2_from']} | {cells}")
    cal["anchor"] = res
    B.OUT.write_text(json.dumps(cal))


if __name__ == "__main__":
    main()
