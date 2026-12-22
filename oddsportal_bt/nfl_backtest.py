"""NFL (American football) backtest of the SportyBet markets that can carry SHORT prices (1.20-1.50).

What SportyBet really offers (checked live 2026-12-20, 27 NFL games, factsCenter event API; see tracking/results_nfl.md):
  - player props 914 passing yds, 915 completions, 916 passing TDs, 917 carries, 918 rushing yds, 919 receiving yds,
    920 receptions: ONE main line per player, Over/Under, both about 1.85 (no alt-line ladder). Only low lines
    (receptions O0.5 / U1.5, passing TDs O0.5 / U1.5) reach 1.41-1.50.
  - 1235 Player touchdowns 1+/2+/3+ (incl. OT): the 1+ of a lead running back reaches 1.26-1.45.
  - team markets that go short for a favourite: 219 Winner incl. OT, 1 1X2, 64 1st half draw no bet, 60 1st half 1X2,
    302 1st quarter DNB, 230 Race to 10/15/20 points incl. OT, 47 HT/FT, 83 2nd half 1X2.
  - all match totals/handicaps/specials (931-934) are single ~50/50 lines: no Tier 1 potential, not tested.

SportyBet American football rules (read headless 2026-12-20, sportybet.com/ng/help?nav=sports):
  - "Markets do not consider overtime unless otherwise stated." (1X2, 1st half, quarter markets = regulation;
    Winner / Race to X / player markets say "incl. overtime").
  - Player markets: "All offered players are considered as runners." Players of the defence or special team are
    "d/st player" for settlement (so a punt/kick return or defensive TD does NOT count for a listed player).
    NO void rule for a player who does not play -> a listed player who sits out is (probably) a LOSING Over/1+ leg.
  - statistics "provided by official associations" (NFL official stats = nflverse source).

Data (tracking/nfl, nflverse, free): stats_player_week_{y}.csv (official per-game stats incl. OT),
snap_counts_new_{y}.csv (who took part: a player with snaps but no stat line had 0), games.csv (closing spread/total,
starting QBs), play_by_play_{y}.csv.gz (quarter/half scores, scoring order, OT check).

Models (inputs strictly from games BEFORE the one predicted):
  player   mu = 0.5 mean(last 6) + 0.5 mean(last 16 games played), shrunk to the position mean (weight 2 games),
           x (opponent allowed per game, last 16 / league)^0.5 x (implied team points / his prior games' implied)^b
           counts (receptions, completions, carries, TDs): negative binomial, dispersion fitted on TRAIN;
           yards: empirical distribution of actual/mu in mu-buckets, fitted on TRAIN.
  team     logistic on the closing point spread for that side (+ total line for race-to-X), fitted on TRAIN.
TRAIN = 2019-2023 (team markets: 2009-2023), TEST = 2024-2025 (never used for fitting). 2026 so far = extra check.
Pass (project rule): every band from a threshold up wins >= 82% with n >= 200, TEST pooled from the threshold up
n >= 100 and >= 82% -> Tier 1; same with 78% -> Tier 2.

  python nfl_backtest.py           -> prints + reports/nfl_calib.json
  python nfl_backtest.py --live    also scores SportyBet's live NFL selections now (no booking)
"""
import argparse, bisect, collections, gzip, json, math, re, statistics as S, sys, time, unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).parent
NFL = HERE.parent / "tracking" / "nfl"
SEASONS = range(2019, 2027)
TEAM_SEASONS = range(2009, 2027)
BANDS = ["0.70", "0.75", "0.80", "0.85", "0.90+"]

STATS = ["completions", "attempts", "passing_yards", "passing_tds", "carries", "rushing_yards", "rushing_tds",
         "receptions", "targets", "receiving_yards", "receiving_tds"]
# market -> (stat, kind, SportyBet-style lines, live market id)
MARKETS = {
    "receptions": ("receptions", "count", [0.5, 1.5, 2.5, 3.5, 4.5, 5.5, 6.5, 7.5], "920"),
    "receiving yards": ("receiving_yards", "yards", [x + 0.5 for x in range(4, 100, 5)], "919"),
    "carries": ("carries", "count", [x + 0.5 for x in range(4, 23)], "917"),
    "rushing yards": ("rushing_yards", "yards", [x + 0.5 for x in range(4, 95, 5)], "918"),
    "completions": ("completions", "count", [x + 0.5 for x in range(14, 28)], "915"),
    "passing yards": ("passing_yards", "yards", [x + 0.5 for x in range(160, 320, 10)], "914"),
    "passing TDs": ("passing_tds", "count", [0.5, 1.5, 2.5], "916"),
    "anytime TD": ("off_tds", "count", [0.5, 1.5], "1235"),
}
IMP_POW = {"receptions": 0.3, "receiving yards": 0.5, "carries": 0.3, "rushing yards": 0.5, "completions": 0.3,
           "passing yards": 0.5, "passing TDs": 0.8, "anytime TD": 0.8}


def fmean(x):
    x = list(x)
    return sum(x) / len(x)


def band(p):
    return "0.90+" if p >= .90 else f"{math.floor(p * 20) / 20:.2f}"


def part_of(season):
    return "TEST" if season in (2024, 2025) else ("2026" if season >= 2026 else "train")


def nb_cdf(k, mu, r):
    """P(X <= k) negative binomial mean mu size r (Poisson if r is None)"""
    if k < 0:
        return 0.0
    if r is None:
        t, c = math.exp(-mu), 0.0
        for i in range(int(k) + 1):
            c += t; t *= mu / (i + 1)
        return c
    p = r / (r + mu)
    pm, c = p ** r, 0.0
    for i in range(int(k) + 1):
        c += pm; pm *= (i + r) / (i + 1) * (1 - p)
    return c


# ---------------------------------------------------------------------------------------------------- data
def load_games():
    g = pd.read_csv(NFL / "games.csv", low_memory=False)
    g = g[g.season.isin(TEAM_SEASONS)].copy()
    g["gameday"] = pd.to_datetime(g.gameday)
    return g.sort_values(["gameday", "gametime", "game_id"]).reset_index(drop=True)


def load_players():
    """one row per player-game he TOOK PART in (stat row or offensive/special-teams snaps); missing stats = 0"""
    rows = []
    for y in SEASONS:
        f = NFL / f"stats_player_week_{y}.csv"
        if not f.exists():
            continue
        d = pd.read_csv(f, low_memory=False)
        d = d[d.position.isin(["QB", "RB", "WR", "TE", "FB"])]
        d = d[["player_id", "player_display_name", "position", "season", "week", "game_id", "team", "opponent_team"] + STATS]
        s = pd.read_csv(NFL / f"snap_counts_new_{y}.csv", low_memory=False) if (NFL / f"snap_counts_new_{y}.csv").exists() else None
        if s is not None:
            s = s[s.position.isin(["QB", "RB", "WR", "TE", "FB"]) & ((s.offense_snaps > 0) | (s.st_snaps > 0)) & s.gsis_id.notna()]
            s = s.rename(columns={"gsis_id": "player_id", "player": "player_display_name", "opponent": "opponent_team"})
            s = s[["player_id", "player_display_name", "position", "season", "week", "game_id", "team", "opponent_team", "offense_snaps"]]
            d = d.merge(s[["player_id", "game_id", "offense_snaps"]], on=["player_id", "game_id"], how="left")
            extra = s[~s.set_index(["player_id", "game_id"]).index.isin(d.set_index(["player_id", "game_id"]).index)].copy()
            for c in STATS:
                extra[c] = 0
            d = pd.concat([d, extra], ignore_index=True)
        rows.append(d)
    p = pd.concat(rows, ignore_index=True)
    for c in STATS:
        p[c] = p[c].fillna(0)
    p["off_tds"] = p.rushing_tds + p.receiving_tds  # offensive TDs only (d/st TDs are not credited by SportyBet)
    return p


def load_pbp():
    """per game: quarter scores (1-4, 5 = OT), scoring sequence, from nflverse play-by-play"""
    cache = NFL / "_pbp_game_summary.json"
    files = sorted(NFL.glob("play_by_play_*.csv.gz"))
    sig = [f.name + str(f.stat().st_size) for f in files]
    if cache.exists():
        c = json.loads(cache.read_text())
        if c.get("sig") == sig:
            return c["games"]
    out = {}
    for f in files:
        try:
            d = pd.read_csv(f, usecols=["game_id", "play_id", "qtr", "total_home_score", "total_away_score"], low_memory=False)
        except Exception as e:
            print("  skip", f.name, e); continue
        d = d.dropna(subset=["total_home_score"]).sort_values(["game_id", "play_id"])
        for gid, x in d.groupby("game_id", sort=False):
            h, a, q = x.total_home_score.to_numpy(), x.total_away_score.to_numpy(), x.qtr.to_numpy()
            qs = {}
            for k in range(1, 6):
                m = q <= k
                if m.any():
                    qs[k] = [int(h[m][-1]), int(a[m][-1])]
            seq, last = [], (0, 0)
            for hh, aa in zip(h, a):
                if (hh, aa) != last:
                    seq.append([int(hh), int(aa)]); last = (hh, aa)
            out[gid] = {"q": qs, "seq": seq, "final": [int(h[-1]), int(a[-1])]}
        print(f"  pbp {f.name}: {d.game_id.nunique()} games")
    cache.write_text(json.dumps({"sig": sig, "games": out}))
    return out


# ---------------------------------------------------------------------------------------------------- player model
class State:
    """rolling histories, fed game by game in date order"""

    def __init__(self):
        self.ph = collections.defaultdict(lambda: collections.deque(maxlen=16))      # player -> [(stats dict, imp)]
        self.allow = collections.defaultdict(lambda: collections.deque(maxlen=16))   # team -> [dict allowed]
        self.lg = collections.defaultdict(lambda: collections.deque(maxlen=600))     # stat -> league per-team-game
        self.pos = collections.defaultdict(lambda: collections.deque(maxlen=3000))   # (pos, stat) -> player-game values
        self.meta = {}                                                              # player -> (name, pos, team)
        self.snap_pos, self.snap_lg = {}, {}

    def snapshot(self):
        """league / position means as they stood before this week's games (cached for speed)"""
        self.snap_pos = {k: sum(v) / len(v) for k, v in self.pos.items() if len(v) > 100}
        self.snap_lg = {k: sum(v) / len(v) for k, v in self.lg.items() if len(v) > 50}

    def mu(self, pid, pos, market, opp, imp):
        stat = MARKETS[market][0]
        H = self.ph[pid]
        if len(H) < 6 or len(self.allow[opp]) < 6:
            return None
        v = [h[0][stat] for h in H]
        raw = 0.5 * fmean(v[-6:]) + 0.5 * fmean(v)
        pm = self.snap_pos.get((pos, stat), raw)
        m = (len(v) * raw + 2 * pm) / (len(v) + 2)
        grp = "QB" if stat in ("completions", "passing_yards", "passing_tds") else ("RB" if stat in ("carries", "rushing_yards") else "ALL")
        key = (grp, stat)
        lg = self.snap_lg.get(key)
        if lg and lg > 0:
            m *= max(fmean(a.get(key, 0.0) for a in self.allow[opp]) / lg, 0.3) ** 0.5
        pimp = [h[1] for h in H if h[1]]
        if imp and pimp:
            m *= (imp / fmean(pimp)) ** IMP_POW[market]
        return max(m, 0.02)

    def eligible(self, pid, pos, market, is_start_qb):
        H = self.ph[pid]
        if len(H) < 6:
            return False
        st = MARKETS[market][0]
        if st in ("completions", "passing_yards", "passing_tds"):
            return is_start_qb
        if st in ("carries", "rushing_yards"):
            return is_start_qb or (pos in ("RB", "FB") and fmean(h[0]["carries"] for h in H) >= 3)
        if st in ("receptions", "receiving_yards"):
            return pos in ("WR", "TE", "RB") and fmean(h[0]["targets"] for h in H) >= 1.5
        return is_start_qb or (pos in ("RB", "WR", "TE") and fmean(h[0]["targets"] + h[0]["carries"] for h in H) >= 3)

    def update(self, game_rows, imps):
        per_team = collections.defaultdict(lambda: collections.defaultdict(float))
        for r in game_rows:
            d = {s: float(r[s]) for s in STATS + ["off_tds"]}
            self.ph[r["player_id"]].append((d, imps.get(r["team"])))
            self.meta[r["player_id"]] = (r["player_display_name"], r["position"], r["team"])
            grp_q = r["position"] == "QB"
            for s in STATS + ["off_tds"]:
                per_team[r["team"]][("ALL", s)] += d[s]
                if grp_q:
                    per_team[r["team"]][("QB", s)] += d[s]
                if r["position"] in ("RB", "FB"):
                    per_team[r["team"]][("RB", s)] += d[s]
                self.pos[(r["position"], s)].append(d[s])
        teams = list(per_team)
        if len(teams) == 2:
            for t, o in ((teams[0], teams[1]), (teams[1], teams[0])):
                self.allow[o].append(dict(per_team[t]))  # what o's defence allowed
                for k, v in per_team[t].items():
                    self.lg[k].append(v)


def implied(g, home):
    """implied points for home/away from closing spread (home favoured if > 0) and total"""
    if pd.isna(g.spread_line) or pd.isna(g.total_line):
        return None
    sp = g.spread_line if home else -g.spread_line
    return g.total_line / 2 + sp / 2


def player_pass(games, players):
    """one chronological pass: (part, market, line, mu, actual, meta) for every eligible player-game"""
    st = State()
    by_game = {gid: x.to_dict("records") for gid, x in players.groupby("game_id")}
    out, last_week = [], None
    for g in games.itertuples():
        if g.season not in SEASONS:
            continue
        rows = by_game.get(g.game_id)
        if not rows or pd.isna(g.home_score):
            continue
        imps = {g.home_team: implied(g, True), g.away_team: implied(g, False)}
        starters = {g.home_qb_id, g.away_qb_id}
        part = part_of(g.season)
        if g.week != last_week:
            st.snapshot(); last_week = g.week
        for r in rows:
            opp = g.away_team if r["team"] == g.home_team else g.home_team
            for mk, (stat, kind, lines, _) in MARKETS.items():
                if not st.eligible(r["player_id"], r["position"], mk, r["player_id"] in starters):
                    continue
                mu = st.mu(r["player_id"], r["position"], mk, opp, imps.get(r["team"]))
                if mu is not None:
                    out.append((part, mk, mu, float(r[stat])))
        st.update(rows, imps)
    return out, st


def fit_player(pred):
    par = {}
    for mk, (stat, kind, lines, _) in MARKETS.items():
        rows = [(mu, v) for part, m, mu, v in pred if part == "train" and m == mk]
        if not rows:
            continue
        mus = np.array([r[0] for r in rows]); vs = np.array([r[1] for r in rows])
        cal = float(vs.mean() / mus.mean())  # global level correction fitted on TRAIN
        mus = mus * cal
        if kind == "count":
            excess = float(np.mean((vs - mus) ** 2) - mus.mean())
            par[mk] = {"cal": cal, "r": float(np.mean(mus ** 2) / excess) if excess > 0 else None}
        else:
            edges = list(np.quantile(mus, [0.2, 0.4, 0.6, 0.8]))
            buckets = [[] for _ in range(5)]
            for m, v in zip(mus, vs):
                buckets[bisect.bisect(edges, m)].append(v / m)
            par[mk] = {"cal": cal, "edges": edges, "ratios": [sorted(b) for b in buckets]}
    return par


def p_over(mk, mu, line, par):
    P = par[mk]
    mu = mu * P["cal"]
    if MARKETS[mk][1] == "count":
        return 1 - nb_cdf(math.floor(line), mu, P["r"])
    R = P["ratios"][bisect.bisect(P["edges"], mu)]
    return 1 - bisect.bisect_right(R, line / mu) / len(R)


def tally(res, key, part, p, won):
    for k in (key, f"{key} {part}"):
        b = band(p)
        res[k].setdefault(b, [0, 0])
        res[k][b][0] += int(won); res[k][b][1] += 1


def player_calib(pred, par):
    res = collections.defaultdict(dict)
    for part, mk, mu, v in pred:
        for line in MARKETS[mk][2]:
            po = p_over(mk, mu, line, par)
            for side, p, won in (("Over", po, v > line), ("Under", 1 - po, v < line)):
                if p >= 0.70:
                    tally(res, f"{mk} {side}", part, p, won)
                    tally(res, f"{mk} {side} {line}", part, p, won)
    return res


# ---------------------------------------------------------------------------------------------------- team model
TEAM_MKTS = ["winner incl OT", "1X2 regulation", "1st half DNB", "1st half 1X2", "1st quarter DNB", "2nd half 1X2",
             "HT/FT side/side", "race to 10", "race to 15", "race to 20"]


def team_rows(games, pbp):
    """(part, market, spread for side, total line, outcome or None=void) for both sides of every game"""
    out = []
    for g in games.itertuples():
        if pd.isna(g.home_score) or pd.isna(g.spread_line) or pd.isna(g.total_line):
            continue
        P = pbp.get(g.game_id)
        part = part_of(g.season)
        for home in (True, False):
            s = g.spread_line if home else -g.spread_line
            i, j = (0, 1) if home else (1, 0)
            fh, fa = (g.home_score, g.away_score) if home else (g.away_score, g.home_score)
            out.append((part, "winner incl OT", s, g.total_line, None if fh == fa else fh > fa))
            if not P or 4 not in P["q"] or 2 not in P["q"] or 1 not in P["q"]:
                continue
            q1, h2, q4 = P["q"][1], P["q"][2], P["q"][4]
            if [int(g.home_score), int(g.away_score)] != P["final"]:
                continue  # pbp disagrees with the official final score: skip
            out.append((part, "1X2 regulation", s, g.total_line, q4[i] > q4[j]))
            out.append((part, "1st half DNB", s, g.total_line, None if h2[i] == h2[j] else h2[i] > h2[j]))
            out.append((part, "1st half 1X2", s, g.total_line, h2[i] > h2[j]))
            out.append((part, "1st quarter DNB", s, g.total_line, None if q1[i] == q1[j] else q1[i] > q1[j]))
            out.append((part, "2nd half 1X2", s, g.total_line, (q4[i] - h2[i]) > (q4[j] - h2[j])))
            out.append((part, "HT/FT side/side", s, g.total_line, h2[i] > h2[j] and q4[i] > q4[j]))
            for X in (10, 15, 20):
                first = next((("me" if sc[i] >= X else "opp") for sc in P["seq"] if sc[i] >= X or sc[j] >= X), None)
                out.append((part, f"race to {X}", s, g.total_line, None if first is None else first == "me"))
    return out


def logit_fit(X, y, iters=50):
    X = np.column_stack([np.ones(len(X))] + [X[:, k] for k in range(X.shape[1])])
    b = np.zeros(X.shape[1])
    for _ in range(iters):
        p = 1 / (1 + np.exp(-X @ b))
        W = p * (1 - p)
        H = X.T @ (X * W[:, None]) + 1e-6 * np.eye(len(b))
        b += np.linalg.solve(H, X.T @ (y - p))
    return b.tolist()


def team_feat(mk, s, t):
    return [s, s * t / 45.0] if mk.startswith("race") else [s]


def team_p(b, mk, s, t):
    x = np.array([1.0] + team_feat(mk, s, t))
    return float(1 / (1 + math.exp(-x @ np.array(b))))


def team_calib(rows):
    par, res = {}, collections.defaultdict(dict)
    for mk in TEAM_MKTS:
        tr = [(s, t, y) for part, m, s, t, y in rows if m == mk and part == "train" and y is not None]
        if len(tr) < 500:
            continue
        X = np.array([team_feat(mk, s, t) for s, t, _ in tr]); Y = np.array([float(y) for *_, y in tr])
        par[mk] = logit_fit(X, Y)
    for part, mk, s, t, y in rows:
        if mk in par and y is not None:
            p = team_p(par[mk], mk, s, t)
            if p >= 0.70:
                tally(res, mk, part, p, y)
    return par, res


# ---------------------------------------------------------------------------------------------------- verdicts
def verdict(C, key, bar):
    """lowest band from which every band up wins >= bar with n >= 200, TEST pooled (n >= 100) >= bar"""
    A, T = C.get(key, {}), C.get(key + " TEST", {})
    for i, b in enumerate(BANDS):
        up = BANDS[i:]
        if all(A.get(x, [0, 0])[1] >= 200 and A[x][0] / A[x][1] >= bar for x in up):
            tw, tn = sum(T.get(x, [0, 0])[0] for x in up), sum(T.get(x, [0, 0])[1] for x in up)
            if tn >= 100 and tw / tn >= bar:
                return b
    return None


def summarise(C):
    out = {}
    for k in sorted(C):
        if k.endswith((" TEST", " train", " 2026")):
            continue
        t1, t2 = verdict(C, k, .82), verdict(C, k, .78)
        out[k] = {"tier1_from": t1, "tier2_from": t2, "bands": C[k], "TEST": C.get(k + " TEST", {}),
                  "y2026": C.get(k + " 2026", {})}
    return out


def show(C, keys):
    for k in keys:
        cells = []
        for b in BANDS:
            w, n = C.get(k, {}).get(b, [0, 0])
            if n:
                tw, tn = C.get(k + " TEST", {}).get(b, [0, 0])
                cells.append(f"{b}: {w / n:5.1%} n={n:<5}" + (f" test {tw / tn:4.0%}/{tn}" if tn else ""))
        if cells:
            t1, t2 = verdict(C, k, .82), verdict(C, k, .78)
            tag = f"T1 from {t1}" if t1 else (f"T2 from {t2}" if t2 else "fail")
            print(f"  {k:34} [{tag:12}] " + " | ".join(cells))


# ---------------------------------------------------------------------------------------------------- live check
TEAM = {"Arizona Cardinals": "ARI", "Atlanta Falcons": "ATL", "Baltimore Ravens": "BAL", "Buffalo Bills": "BUF",
        "Carolina Panthers": "CAR", "Chicago Bears": "CHI", "Cincinnati Bengals": "CIN", "Cleveland Browns": "CLE",
        "Dallas Cowboys": "DAL", "Denver Broncos": "DEN", "Detroit Lions": "DET", "Green Bay Packers": "GB",
        "Houston Texans": "HOU", "Indianapolis Colts": "IND", "Jacksonville Jaguars": "JAX", "Kansas City Chiefs": "KC",
        "Las Vegas Raiders": "LV", "Los Angeles Chargers": "LAC", "Los Angeles Rams": "LA", "Miami Dolphins": "MIA",
        "Minnesota Vikings": "MIN", "New England Patriots": "NE", "New Orleans Saints": "NO", "New York Giants": "NYG",
        "New York Jets": "NYJ", "Philadelphia Eagles": "PHI", "Pittsburgh Steelers": "PIT", "San Francisco 49ers": "SF",
        "Seattle Seahawks": "SEA", "Tampa Bay Buccaneers": "TB", "Tennessee Titans": "TEN", "Washington Commanders": "WAS"}
LIVE_PLAYER = {"914": "passing yards", "915": "completions", "916": "passing TDs", "917": "carries",
               "918": "rushing yards", "919": "receiving yards", "920": "receptions"}


def plain(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\b(jr|sr|ii|iii|iv|v)\b\.?", "", s.replace(".", ""))
    return re.sub(r"[^a-z ]", "", s).strip()


def live(st, games, ppar, tpar, C, CT):
    from book_favs import http, sporty_all
    from sporty_archive import sport_list
    sid = next(k for k, v in sport_list().items() if v == "american-football")
    evs = [e for e in sporty_all(sid) if "NFL" in e.get("_tour", "") and e.get("estimateStartTime", 0) / 1000 > time.time()]
    up = games[games.home_score.isna() & (games.season == games.season.max())]
    names = collections.defaultdict(list)  # (team, last, first initial) -> pids
    for pid, (nm, pos, team) in st.meta.items():
        parts = plain(nm).split()
        if len(parts) >= 2:
            names[(team, parts[-1], parts[0][:1])].append(pid)
    tiers = {k: (verdict(C, k, .82), verdict(C, k, .78)) for k in C}
    tiers.update({k: (verdict(CT, k, .82), verdict(CT, k, .78)) for k in CT})
    sel, short = [], 0
    for e in evs:
        h, a = TEAM.get(e["homeTeamName"]), TEAM.get(e["awayTeamName"])
        g = up[(up.home_team == h) & (up.away_team == a)]
        if g.empty:
            print("  no schedule row:", e["homeTeamName"], e["awayTeamName"]); continue
        g = g.iloc[0]
        d = http(f"https://www.sportybet.com/api/ng/factsCenter/event?eventId={e['eventId']}&productId=3").get("data") or {}
        for m in d.get("markets") or []:
            mid = str(m.get("id"))
            for o in m.get("outcomes") or []:
                if not (o.get("odds") and o.get("probability")):
                    continue
                price, pb = float(o["odds"]), float(o["probability"])
                if price < 1.20 or price > 1.60:
                    continue
                short += 1
                key = p = None
                if mid in LIVE_PLAYER or mid == "1235":
                    if mid == "1235":
                        nm, mk = o.get("playerName") or "", "anytime TD"
                        k = int(re.sub(r"\D", "", o.get("playerScore") or "") or 1)
                        line, side = k - 0.5, "Over"
                    else:
                        mk = LIVE_PLAYER[mid]
                        nm = (m.get("desc") or "").split(" total ")[0]
                        line = float(re.search(r"total=([\d.]+)", m.get("specifier") or "").group(1))
                        side = o["desc"].split()[0]
                    if "," not in nm:
                        continue
                    last, first = (plain(x) for x in nm.split(",", 1))
                    last = last.split()[-1] if last else last
                    hits = [(pid, t) for t in (h, a) for pid in names.get((t, last, first[:1]), [])]
                    if len(hits) != 1:
                        print(f"    unmatched {nm} ({e['homeTeamName']})"); continue
                    pid, t = hits[0]
                    opp = a if t == h else h
                    pos = st.meta[pid][1]
                    is_qb = pid in (g.home_qb_id, g.away_qb_id) or pos == "QB"
                    if not st.eligible(pid, pos, mk, is_qb):
                        print(f"    not eligible / too little history: {nm} {mk}"); continue
                    mu = st.mu(pid, pos, mk, opp, implied(g, t == h))
                    if mu is None:
                        continue
                    po = p_over(mk, mu, line, ppar)
                    p = po if side == "Over" else 1 - po
                    key = f"{mk} {side} {line}" if f"{mk} {side} {line}" in C else f"{mk} {side}"  # the line's own result when tested
                    desc = f"{nm} {mk} {side} {line}"
                else:
                    s = g.spread_line if o["desc"].startswith("Home") else -g.spread_line
                    mk = {"219": "winner incl OT", "1": "1X2 regulation", "64": "1st half DNB", "60": "1st half 1X2",
                          "302": "1st quarter DNB", "83": "2nd half 1X2"}.get(mid)
                    if mid == "230":
                        nr = re.search(r"pointnr=(\d+)", m.get("specifier") or "")
                        mk = f"race to {nr.group(1)}" if nr else None
                    if mid == "47" and o["desc"] in ("Home/Home", "Away/Away"):
                        mk = "HT/FT side/side"
                    if not mk or mk not in tpar or not o["desc"].split("/")[0] in ("Home", "Away"):
                        continue
                    p = team_p(tpar[mk], mk, s, g.total_line)
                    key, desc = mk, f"{o['desc']} {m.get('desc')}"
                t1, t2 = tiers.get(key, (None, None))
                bands_ok = lambda thr: thr is not None and BANDS.index(band(p)) >= BANDS.index(thr) if p >= .70 else False
                tier = 1 if bands_ok(t1) else (2 if bands_ok(t2) else None)
                gap_ok = bool(0 <= p - pb <= 0.15)
                sel.append({"game": f"{e['homeTeamName']} v {e['awayTeamName']}", "sel": desc, "price": price, "sportybet": round(pb, 3),
                            "model": round(p, 3), "key": key, "tier": tier, "gap_ok": gap_ok, "qualifies": bool(tier and gap_ok)})
        time.sleep(0.3)
    print(f"\nLIVE: {len(evs)} NFL games, {short} selections priced 1.20-1.60, {len(sel)} modelled, "
          f"{sum(s['qualifies'] for s in sel)} qualify (validated tier band + model 0-15 pts above SportyBet)")
    for s in sorted(sel, key=lambda r: -r["model"]):
        print(f"  {'T' + str(s['tier']) if s['tier'] else '--'} {'OK ' if s['qualifies'] else '   '} {s['game'][:34]:34} {s['sel'][:52]:52} "
              f"@{s['price']:.2f} SB {s['sportybet']:.0%} model {s['model']:.0%}")
    return sel


# ---------------------------------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true")
    a = ap.parse_args()
    games = load_games()
    players = load_players()
    print(f"{len(games)} games {games.season.min()}-{games.season.max()}, {len(players)} player-games")
    pred, st = player_pass(games, players)
    ppar = fit_player(pred)
    print("TRAIN fit:", {k: {"cal": round(v["cal"], 3), "r": (round(v["r"], 2) if v.get("r") else v.get("r"))} for k, v in ppar.items()})
    PC = player_calib(pred, ppar)
    print("\n=== PLAYER PROPS: model said -> really happened (TEST 2024-25 = test rate/n)")
    show(PC, sorted(k for k in PC if not k.endswith((" TEST", " train", " 2026")) and not re.search(r"\d$", k)))
    print("\n  per line (SportyBet short-price candidates):")
    show(PC, [k for k in sorted(PC) if re.search(r"(receptions Over 0.5|receptions Under 1.5|receptions Under 2.5|passing TDs (Over 0.5|Under 1.5|Under 2.5)|anytime TD Over 0.5)$", k)])
    pbp = load_pbp()
    trows = team_rows(games, pbp)
    tpar, TC = team_calib(trows)
    print("\n=== TEAM MARKETS (logistic on closing spread, TRAIN 2009-2023):", {k: [round(x, 3) for x in v] for k, v in tpar.items()})
    show(TC, TEAM_MKTS)
    report = {"generated": time.strftime("%Y-%m-%d %H:%M"), "train": "2019-2023 (team markets 2009-2023)", "test": "2024-2025",
              "player_params": {k: {kk: vv for kk, vv in v.items() if kk != "ratios"} for k, v in ppar.items()},
              "team_params": tpar, "player": summarise(PC), "team": summarise(TC)}
    if a.live:
        report["live"] = live(st, games, ppar, tpar, PC, TC)
        report["live_checked"] = time.strftime("%Y-%m-%d %H:%M")
    (HERE / "reports" / "nfl_calib.json").write_text(json.dumps(report, indent=1, default=str))
    print("\nwrote reports/nfl_calib.json")


if __name__ == "__main__":
    main()
