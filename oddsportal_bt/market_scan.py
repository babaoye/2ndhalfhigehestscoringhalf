"""Which SportyBet football markets are mispriced?  (score-based markets only - corners/cards/players have no history)

True chance of every outcome = what happened in the 400 most similar past games (24k games with closing 1X2 +
O/U 2.5 odds and half-time scores, 33 leagues). Similar = same home win / away win / over-2.5 chance.
  1. validate: model fitted on old seasons, checked on 2025/26-2026/27 (predicted vs actual, per market)
  2. scan:     SportyBet prices for upcoming games in those leagues -> expected value per outcome, summary per market

  python market_scan.py validate
  python market_scan.py scan [--games 250]
"""
import collections, json, re, sqlite3, sys, time, urllib.parse
from functools import lru_cache
from pathlib import Path

import numpy as np
from sklearn.neighbors import NearestNeighbors

from backtest import consensus
from book_favs import http

HERE = Path(__file__).parent
TEST = {"2025/2026", "2026/2027"}
K = 400
LEAGUE_WORDS = ["Premier League", "LaLiga", "Serie A", "Bundesliga", "Ligue 1", "Eredivisie", "Super Lig", "Pro League",
                "Liga Portugal", "Premiership", "Championship", "League One", "League Two", "MLS", "Liga Profesional",
                "Brasileiro Serie A", "Champions League", "Europa League", "LaLiga 2", "Serie B", "Ligue 2", "2. Bundesliga",
                "J1 League", "J2 League", "Superliga", "Eerste Divisie", "Super League", "NPFL", "Liga Portugal 2"]
SKIP_CAT = ["Women", "Amateur", "U19", "U21", "U23", "Simulated", "SRL", "eFootball", "Youth"]


# ---------------------------------------------------------------- history
def history():
    con = sqlite3.connect(HERE / "op_backtest.db")
    ou = {}
    for eid, close in con.execute("SELECT eid, close FROM odds WHERE bt=2 AND scope=2 AND line=2.5"):
        c = consensus(json.loads(close or "{}"), 2)
        if c and c[3] >= 3:
            ou[eid] = c[2][0]
    x12 = {}
    for eid, close in con.execute("SELECT eid, close FROM odds WHERE bt=1 AND scope=2"):
        if eid in ou:
            c = consensus(json.loads(close or "{}"), 3)
            if c and c[3] >= 3:
                x12[eid] = c[2]
    X, S, T = [], [], []
    for eid, season, p in con.execute("SELECT eid, season, partial FROM matches WHERE sport='football'"):
        if eid not in x12:
            continue
        m = re.findall(r"(\d+):(\d+)", p or "")
        if len(m) < 2:
            continue
        ph, _, pa = x12[eid]
        X.append((ph, pa, ou[eid]))
        S.append(tuple(int(v) for pair in m[:2] for v in pair))  # h1, a1, h2, a2
        T.append(season in TEST)
    return np.array(X), S, np.array(T)


# ---------------------------------------------------------------- outcome rules: 1 win, 0 lose, 0.5 push (stake back)
def res(h, a):
    return "Home" if h > a else ("Draw" if h == a else "Away")


def ou_(total, spec, desc):
    line = float(spec.split("total=")[1].split("|")[0])
    if total == line:
        return 0.5
    return int(total > line) if desc.startswith("Over") else int(total < line)


def rng(v, d):
    d = d.strip()
    if d.endswith("+"):
        return int(v >= int(d[:-1]))
    if d.lower() == "no goal":
        return int(v == 0)
    if "-" in d:
        lo, hi = d.split("-")
        return int(int(lo) <= v <= int(hi))
    return int(v == int(d))


@lru_cache(maxsize=None)
def outcome(mid, spec, desc, s):
    h1, a1, h2, a2 = s
    H, A = h1 + h2, a1 + a2
    half = {"60": (h1, a1), "63": (h1, a1), "64": (h1, a1), "68": (h1, a1), "69": (h1, a1), "70": (h1, a1), "71": (h1, a1),
            "74": (h1, a1), "75": (h1, a1), "76": (h1, a1), "77": (h1, a1), "81": (h1, a1), "552": (h1, a1),
            "83": (h2, a2), "85": (h2, a2), "86": (h2, a2), "90": (h2, a2), "91": (h2, a2), "92": (h2, a2), "93": (h2, a2),
            "94": (h2, a2), "95": (h2, a2), "96": (h2, a2), "97": (h2, a2), "98": (h2, a2), "553": (h2, a2)}
    h, a = half.get(mid, (H, A))
    yes = desc.lower().startswith("yes")
    if mid in ("1", "60", "83"):
        return int(res(h, a) == desc)
    if mid in ("10", "63", "85"):
        return int(res(h, a) in desc.split(" or "))
    if mid in ("11", "64", "86"):
        return 0.5 if h == a else int(res(h, a) == desc)
    if mid in ("18", "68", "90"):
        return ou_(h + a, spec, desc)
    if mid in ("19", "69", "91"):
        return ou_(h, spec, desc)
    if mid in ("20", "70", "92"):
        return ou_(a, spec, desc)
    if mid in ("21", "71", "93"):
        return rng(h + a, desc)
    if mid == "23":
        return rng(H, desc)
    if mid == "24":
        return rng(A, desc)
    if mid in ("26", "74", "94"):
        return int(((h + a) % 2 == 1) == (desc == "Odd"))
    if mid in ("29", "75", "95"):
        return int((h > 0 and a > 0) == yes)
    if mid in ("31", "76", "96"):
        return int((a == 0) == yes)
    if mid in ("32", "77", "97"):
        return int((h == 0) == yes)
    if mid == "33":
        return int((H > A and A == 0) == yes)
    if mid == "34":
        return int((A > H and H == 0) == yes)
    if mid == "35":
        r, g = desc.split(" & ")
        return int(res(H, A) == r and ((H > 0 and A > 0) == (g.lower() == "yes")))
    if mid == "36":
        o, g = desc.split(" & ")
        return int(ou_(H + A, spec, o) == 1 and ((H > 0 and A > 0) == (g.lower() == "yes")))
    if mid == "37":
        r, o = desc.split(" & ")
        return int(res(H, A) == r and ou_(H + A, spec, o) == 1)
    if mid in ("45", "81", "98"):
        if not re.fullmatch(r"\d+:\d+", desc):
            return None
        x, y = map(int, desc.split(":"))
        return int((h, a) == (x, y))
    if mid == "47":
        f, t = desc.split("/")
        return int(res(h1, a1) == f and res(H, A) == t)
    if mid == "48":
        return int((h1 > a1 and h2 > a2) == yes)
    if mid == "49":
        return int((a1 > h1 and a2 > h2) == yes)
    if mid == "50":
        return int((h1 > a1 or h2 > a2) == yes)
    if mid == "51":
        return int((a1 > h1 or a2 > h2) == yes)
    if mid in ("52", "53", "54"):
        g1, g2 = {"52": (h1 + a1, h2 + a2), "53": (h1, h2), "54": (a1, a2)}[mid]
        w = "1st half" if g1 > g2 else ("2nd half" if g2 > g1 else "Equal")
        return int(w == desc)
    if mid == "55":
        f, t = desc.split("/")
        return int(((h1 > 0 and a1 > 0) == (f == "Yes")) and ((h2 > 0 and a2 > 0) == (t == "Yes")))
    if mid == "56":
        return int((h1 > 0 and h2 > 0) == yes)
    if mid == "57":
        return int((a1 > 0 and a2 > 0) == yes)
    if mid == "58":
        return int((h1 + a1 > 1.5 and h2 + a2 > 1.5) == yes)
    if mid == "59":
        return int((h1 + a1 < 1.5 and h2 + a2 < 1.5) == yes)
    if mid == "15":
        if desc == "Draw":
            return int(H == A)
        side, n = re.match(r"(Home|Away) by (\d+)(\+?)", desc).group(1, 2)
        diff = H - A if side == "Home" else A - H
        return int(diff >= int(n)) if desc.endswith("+") else int(diff == int(n))
    if mid in ("548", "552", "553"):
        return rng(h + a, desc)
    if mid == "549":
        return rng(H, desc)
    if mid == "550":
        return rng(A, desc)
    if mid in ("854", "855", "856", "857", "858", "859"):
        r = {"854": "Home", "855": "Home", "856": "Draw", "857": "Draw", "858": "Away", "859": "Away"}[mid]
        o = "Over" if mid in ("854", "856", "858") else "Under"
        return int((res(H, A) == r or ou_(H + A, spec, o) == 1) == yes)
    if mid in ("860", "861", "862"):
        r = {"860": "Home", "861": "Draw", "862": "Away"}[mid]
        return int((res(H, A) == r or (H > 0 and A > 0)) == yes)
    if mid in ("863", "864", "865"):
        r = {"863": "Home", "864": "Draw", "865": "Away"}[mid]
        return int((res(H, A) == r or H == 0 or A == 0) == yes)
    if mid == "900984":
        return int((h1 + a1 > 0 and h2 + a2 > 0) == yes)
    if mid == "900027":
        return int((h1 > 0 and a1 > 0 and h2 > 0 and a2 > 0) == yes)
    if mid == "1179":
        return int(res(h1, a1) == desc or res(H, A) == desc)
    return None


def chance(keys, scores):
    """keys [(mid, spec, desc)], scores list of score tuples -> {key: (win share, push share)}"""
    cnt = collections.Counter(scores)
    n = len(scores)
    out = {}
    for k in keys:
        w = p = 0.0
        ok = True
        for s, c in cnt.items():
            r = outcome(k[0], k[1], k[2], s)
            if r is None:
                ok = False
                break
            if r == 0.5:
                p += c
            else:
                w += r * c
        if ok:
            out[k] = (w / n, p / n)
    return out


def sample_keys():
    d = json.load(open(HERE / "reports" / "sporty_event_sample.json"))
    keys = []
    for m in d["markets"]:
        for o in m["outcomes"]:
            k = (m["id"], m.get("specifier") or "", o.get("desc") or "")
            if outcome(*k, (1, 0, 1, 1)) is not None:
                keys.append(k)
    return keys


# ---------------------------------------------------------------- 1. validation
def validate():
    X, S, T = history()
    tr, te = np.where(~T)[0], np.where(T)[0]
    print(f"{len(S)} games with 1X2 + O/U 2.5 + half scores | train {len(tr)} | test {len(te)}")
    nn = NearestNeighbors(n_neighbors=K).fit(X[tr])
    keys = sample_keys()
    rng_ = np.random.default_rng(1)
    pick = rng_.choice(te, size=min(3000, len(te)), replace=False)
    _, idx = nn.kneighbors(X[pick])
    pred = collections.defaultdict(float)
    act = collections.defaultdict(float)
    for gi, nb in zip(pick, idx):
        ch = chance(keys, [S[tr[j]] for j in nb])
        for k, (w, p) in ch.items():
            pred[k] += w
            act[k] += outcome(*k, S[gi]) == 1
    n = len(pick)
    bym = collections.defaultdict(list)
    for k in pred:
        bym[k[0]].append((pred[k] / n, act[k] / n, k))
    print(f"\npredicted vs actual on {n} unseen games, worst outcome per market (points):")
    worst = []
    for mid, v in bym.items():
        e = max(v, key=lambda x: abs(x[0] - x[1]))
        worst.append((abs(e[0] - e[1]), mid, e))
    for d, mid, (p, a, k) in sorted(worst, reverse=True):
        print(f"  {mid:>7} {k[1][:14]:>14} {k[2][:22]:>22}: predicted {p:6.1%} actual {a:6.1%} (off {d*100:.1f})")


# ---------------------------------------------------------------- 2. scan SportyBet
def fair(outs):
    t = sum(1 / v for v in outs.values())
    return {k: (1 / v) / t for k, v in outs.items()}


def scan(max_games=250):
    X, S, _ = history()
    nn = NearestNeighbors(n_neighbors=K).fit(X)
    mk = urllib.parse.quote("1,18")
    evs = []
    for page in range(1, 40):
        d = http(f"https://www.sportybet.com/api/ng/factsCenter/pcUpcomingEvents?sportId=sr%3Asport%3A1"
                 f"&marketId={mk}&pageSize=100&pageNum={page}")
        tours = (d.get("data") or {}).get("tournaments") or []
        if not tours:
            break
        for t in tours:
            cat, name = t.get("categoryName") or "", t.get("name") or ""
            if any(w.lower() == name.lower() or w.lower() in name.lower() for w in LEAGUE_WORDS) and not any(s in cat + name for s in SKIP_CAT):
                for e in t.get("events") or []:
                    e["_tour"] = f"{cat} - {name}"
                    evs.append(e)
    evs = sorted(evs, key=lambda e: e["estimateStartTime"])[:max_games]
    print(f"{len(evs)} SportyBet games in the modelled leagues")
    rows = []
    for i, e in enumerate(evs):
        try:
            dd = http(f"https://www.sportybet.com/api/ng/factsCenter/event?eventId={urllib.parse.quote(e['eventId'])}&productId=3")["data"]
        except Exception:
            continue
        ms = dd.get("markets") or []
        m1 = next((m for m in ms if m["id"] == "1"), None)
        m18 = next((m for m in ms if m["id"] == "18" and m.get("specifier") == "total=2.5"), None)
        if not m1 or not m18:
            continue
        p1 = fair({o["desc"]: float(o["odds"]) for o in m1["outcomes"] if o.get("odds")})
        po = fair({o["desc"]: float(o["odds"]) for o in m18["outcomes"] if o.get("odds")})
        if len(p1) != 3 or len(po) != 2:
            continue
        _, idx = nn.kneighbors([[p1["Home"], p1["Away"], po["Over 2.5"]]])
        nb = [S[j] for j in idx[0]]
        keys, price = [], {}
        for m in ms:
            if m.get("status", 0) != 0:
                continue
            for o in m["outcomes"]:
                if not o.get("odds") or float(o["odds"]) <= 1 or not o.get("isActive", 1):
                    continue
                k = (m["id"], m.get("specifier") or "", o.get("desc") or "")
                keys.append(k)
                price[k] = (float(o["odds"]), m.get("desc"))
        for k, (w, p) in chance(keys, nb).items():
            od, mdesc = price[k]
            ev = w * od + p - 1
            rows.append({"game": f"{e['homeTeamName']} v {e['awayTeamName']}", "tour": e["_tour"], "ko": e["estimateStartTime"],
                         "mid": k[0], "market": mdesc, "spec": k[1], "outcome": k[2], "odds": od, "p": round(w, 4),
                         "push": round(p, 4), "ev": round(ev, 4)})
        if i % 25 == 0:
            print(f"  {i}/{len(evs)} games priced", flush=True)
        time.sleep(0.3)
    json.dump(rows, open(HERE / "reports" / "market_scan.json", "w"))
    summarize(rows)


def summarize(rows):
    by = collections.defaultdict(list)
    for r in rows:
        by[(r["mid"], r["market"])].append(r)
    print(f"\n{len(rows)} priced outcomes. Per market: SportyBet margin vs our chances, and how often an outcome looks like value")
    print(f"{'market':>48} {'outcomes':>8} {'avg EV':>7} {'EV>+5%':>7} {'EV>+10%':>8}")
    out = []
    for (mid, md), v in by.items():
        evs = [r["ev"] for r in v]
        out.append((np.mean(evs), mid, md, len(v), np.mean([x > 0.05 for x in evs]), np.mean([x > 0.10 for x in evs])))
    for avg, mid, md, n, f5, f10 in sorted(out, reverse=True):
        print(f"{(mid + ' ' + (md or ''))[:48]:>48} {n:8d} {avg:+7.1%} {f5:7.0%} {f10:8.0%}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "validate"
    if cmd == "validate":
        validate()
    elif cmd == "scan":
        scan(int(sys.argv[sys.argv.index("--games") + 1]) if "--games" in sys.argv else 250)
    elif cmd == "summary":
        summarize(json.load(open(HERE / "reports" / "market_scan.json")))
