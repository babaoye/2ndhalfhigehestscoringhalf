"""Jackpot ticket: legs whose combined odds reach the payout target (500 stake -> 200M incl. bonus),
choosing legs that keep the MOST real chance per unit of odds added: rank by ln(p)/ln(price), p = our model / consensus chance.
One leg per game. Every leg: price recheck + vet (API-Football / API-Basketball / API-Hockey / API-Rugby / Sportradar tennis).
Share codes only, no money.

  python jackpot.py [target_odds=300000]
"""
import datetime as dt, json, math, sys, time
from book_favs import http, apif_keys, apif_fixtures, sim
from book_batch import price_now, book
from bb_picks import apib_games
from fb_stats_picks import sr

R = "reports/"
TARGET = float(sys.argv[1]) if len(sys.argv) > 1 else 300000
D = sys.argv[2] if len(sys.argv) > 2 else str(dt.date.today())
keys = apif_keys()
cut = (dt.datetime.now() + dt.timedelta(minutes=35)).strftime("%Y-%m-%d %H:%M")


def api_games(host, day):
    for k in keys:
        try:
            d = http(f"https://{host}/games?date={day}&timezone=Africa/Lagos", headers={"x-apisports-key": k, "Accept": "application/json"})
        except Exception:
            continue
        if not d.get("errors"):
            return d.get("response") or []
    return []


def L(f):
    try:
        return json.load(open(R + f))
    except Exception as e:
        print("missing", f, e); return []


pool = []
# today's booked card (hockey/rugby/tennis/Tier2) - already vetted this morning, re-vetted below anyway
for r in L(f"booked_today_{D}.json")["legs"] if L(f"booked_today_{D}.json") else []:
    pool.append({**r, "p": r["model"], "sport": {"HOCKEY": "hockey", "RUGBY": "rugby", "TENNIS": "tennis", "TIER2": "football"}[r["tier"]]})
for r in L(f"hockey_picks_{D}.json"):
    if r["pick"].startswith("Under") and r["model"] >= 0.73:
        pool.append({**r, "p": r["model"], "sport": "hockey", "tier": "HOCKEY"})
for r in L(f"tennis_picks_{D}.json"):
    if r["pick"].startswith("Over"):  # 2026-12-07: tennis total-games Overs 0/3 (straight-sets blowouts) -> out until re-tested
        continue
    pool.append({**r, "p": r["model"], "sport": "tennis", "tier": "TENNIS"})
for r in L(f"rugby_picks_{D}.json"):
    if r["pick"].startswith("Under"):
        pool.append({**r, "p": r["model"], "sport": "rugby", "tier": "RUGBY"})
for r in L(f"bk_points20_{D}_wide.json"):
    # past results: FT match-total Unders weak (8/14) -> only keep those with a big model gap
    weak = r["market"].startswith("Over/Under") and r["pick"].startswith("Under") and r["model"] - r["book"] < 0.08
    if not weak and not r["market"].lower().startswith("1st half"):  # 1H team totals have been losing; FT team totals 21/26
        pool.append({**r, "p": r["model"], "sport": "basketball", "tier": "BKPTS"})
for r in L(f"bk_points20_{D}_team.json"):  # FT team totals only (BK_ONLY=227,228): tracker 25/30 at ~1.57 (book ~60%)
    pool.append({**r, "p": r["model"], "sport": "basketball", "tier": "BKPTS", "real": True})
for r in L(f"fb_stats_all_{D}.json"):
    mk = (r.get("market") or "").lower()
    # Lessons 2026-12-06 (settled legs): shots-on-target UNDERS 3/9 (blown up by strong attacking teams) -> excluded;
    # match goals Over lines 4/7 -> demand a higher model chance. Corners 11/11, offsides 4/4, team goals 11/13 kept.
    if "shots on target" in mk and r["pick"].startswith("Under"):
        continue
    if mk.startswith("over/under") and r["pick"].startswith("Over") and r["model"] < 0.85:
        continue
    if r["model"] >= 0.78 and r["price"] >= 1.20:
        pool.append({**r, "p": r["model"], "sport": "football", "tier": "FBSTATS"})
for r in L(f"op_favs_{D}.json"):
    if r["p"] >= 0.73 and r["edge"] >= -0.05:
        pool.append({**r, "model": r["p"], "book": 1 / r["price"], "market": r["pick"], "sport": "football", "tier": "FAV"})
pool = [r for r in pool if r["ko"] >= cut and r.get("price", r.get("now", 0)) and 1.20 <= (r.get("now") or r["price"]) <= 1.75]


def proven(r):
    """Real hit rate of this leg TYPE in our tracker (647 settled legs to 2026-12-07), shrunk toward 75% (weight 5).
    None = type loses against SportyBet's own odds -> not allowed in the jackpot."""
    m, side, t = (r.get("market") or "").lower(), r["pick"].split()[0], r["tier"]
    h1 = m.startswith("1st half")
    if t == "BKPTS":
        if h1 or m.startswith("over/under"):
            return None                                    # 1H totals 33-60%, FT match totals 50-57%: losing
        return .82                                         # FT team totals (ids 227/228) 25/30, shrunk
    if t == "HOCKEY": return .79                           # 12/15
    if t == "RUGBY": return .827                           # 7/8
    if t == "TENNIS": return .764 if side == "Under" else None   # Unders 10/13; Overs 3/6
    if t in ("FAV", "TIER2"): return .78                   # result/DC 94/121 (break-even)
    if "shots" in m: return None                           # SOT Unders 4/11; Overs too few
    if "offside" in m: return .86                          # 4/4
    if "corner" in m: return .80                           # 9/11
    if "booking" in m: return .85 if h1 and side == "Under" else None   # 1H Under 9/10; bookings Overs unproven -> banned (user 2026-12-08)
    if m.startswith("over/under") or m.startswith("1st half - over/under"):          # match goals
        if h1 and side == "Over":                          # 1H Over 0.5 record 11/12 was ALL at 1.13-1.35 in high-scoring leagues
            return .868 if r.get("now", r.get("price", 9)) <= 1.35 else None   # longer prices (e.g. Granada 1.48, Segunda) unproven
        return .82 if h1 else None                         # FT match goals 73% (book 83%): losing
    return .896 if side == "Under" else None               # team goals: Under 7/7; Over 81% vs book 83% -> losing


for r in pool:
    r["px"] = r.get("now") or r["price"]
    pr = proven(r)
    r["p"] = (pr if r.get("real") else min(r["p"], pr)) if pr else 0  # team totals: model runs BELOW the real 83%, use the record
pool = [r for r in pool if r["p"] > 0]
for r in pool:
    r["score"] = math.log(r["p"]) / math.log(r["px"])  # chance lost per unit of log-odds gained (closer to 0 = better)
best = {}
for r in sorted(pool, key=lambda r: r["score"], reverse=True):
    best.setdefault(r["eventId"], r)
cands = sorted(best.values(), key=lambda r: r["score"], reverse=True)
print(f"{len(pool)} candidate legs, {len(cands)} distinct games")

CAP = 10  # max legs from one sport/leg type, so one model's blind spot can't sink the whole ticket (2026-12-07 lesson)
stat = lambda m: next((k for k in ("corner", "booking", "offside", "shots") if k in m.lower()), "goals")
kind = lambda r: (r["tier"], stat(r.get("market") or "") if r["tier"] == "FBSTATS" else "","Under" if r["pick"].startswith("Under") else "Over" if r["pick"].startswith("Over") else "other")
cache, ok = {}, []
for r in cands:  # vet EVERY qualifying game (user 2026-12-07: "book all that qualify, 50 or more")
    now = price_now(r)
    if not now or now < 1.20:
        print("price gone/too low:", r["game"]); continue
    r["now"] = now
    h, a = r["game"].split(" v ", 1); day = r["ko"][:10]
    if r["sport"] == "tennis":
        mi = ((sr(f"match_info/{r['eventId'].split(':')[-1]}", None) or {}).get("data") or {}).get("match") or {}
        t = mi.get("teams") or {}
        s = sim(h, (t.get("home") or {}).get("name", "")) + sim(a, (t.get("away") or {}).get("name", ""))
        vet = "OK Sportradar" if s >= 1.6 else "FAIL"
    else:
        k = (r["sport"], day)
        if k not in cache:
            cache[k] = (apif_fixtures(day, keys) if r["sport"] == "football" else apib_games(day, keys) if r["sport"] == "basketball"
                        else api_games(f"v1.{r['sport']}.api-sports.io", day)) or []
        G = cache[k]
        f = max(G, key=lambda f: sim(h, f["teams"]["home"]["name"]) + sim(a, f["teams"]["away"]["name"]), default=None)
        s = f and sim(h, f["teams"]["home"]["name"]) + sim(a, f["teams"]["away"]["name"])
        st = f and (f["fixture"]["status"]["short"] if r["sport"] == "football" else f["status"]["short"])
        vet = f"OK {f['league']['name']}" if s and s >= (1.2 if r["sport"] == "football" else 1.0) and st == "NS" else \
            f"FAIL best={f and f['teams']['home']['name']} v {f and f['teams']['away']['name']} {st}"
    if vet.startswith("FAIL"):
        print("vet", vet, "|", r["game"]); continue
    r["vet"] = vet; ok.append(r)
    time.sleep(0.5)

allv = sorted(ok, key=lambda r: r["ko"])  # every vetted qualifying leg
jp, odds, used = [], 1.0, {}               # jackpot: strongest legs (max CAP per type) until odds >= TARGET
for r in ok:
    if odds >= TARGET:
        break
    if used.get(kind(r), 0) < CAP:
        jp.append(r); odds *= r["now"]; used[kind(r)] = used.get(kind(r), 0) + 1
ranked = list(jp)
ok = sorted(jp, key=lambda r: r["ko"])
pw = math.prod(r["p"] for r in ok); pb = math.prod(1 / r["now"] for r in ok)
MAXCH = 4800  # user's rule 2026-12-08: jackpot only if real-record chance is better than 1 in 4,800
if 1 / pw > MAXCH:
    print(f"!! jackpot real-record chance 1 in {1 / pw:,.0f} is WORSE than 1 in {MAXCH:,} -> not booked as jackpot; pool too weak, wait for more strong legs")
    T = {"jackpot": (None, round(odds, 2), len(ok))}
else:
    T = {"jackpot": book(ok)}; time.sleep(1)
T["all"] = book(allv); time.sleep(1)
if not T["all"][0]:  # SportyBet selection limit -> split
    for i in range(0, len(allv), 40):
        T[f"all_part{i // 40 + 1}"] = book(allv[i:i + 40]); time.sleep(1)
for n in (15, 22):  # strongest-legs tickets: core and middle
    if len(ranked) > n:
        T[f"top{n}"] = book(sorted(ranked[:n], key=lambda r: r["ko"])); time.sleep(1)
print(T)
print(f"{len(ok)} legs, odds {odds:,.0f} | 500 stake -> {500 * odds:,.0f} before bonus | "
      f"chance all win: our models 1 in {1 / pw:,.0f}, SportyBet prices 1 in {1 / pb:,.0f}")
for i, r in enumerate(ok, 1):
    print(f"{i:2d} {r['ko'][5:]} {r['tier']:<8}{r['game'][:38]:<38} | {(r.get('market') or '')[:30]:<30} {r['pick'][:16]:<16} @{r['now']:.2f} p {r['p']:.0%} | {r['vet'][:24]}")
oa = math.prod(r["now"] for r in allv)
print(f"\nALL {len(allv)} qualifying legs, odds {oa:,.0f}, real-record chance 1 in {1 / math.prod(r['p'] for r in allv):,.0f}")
for i, r in enumerate(allv, 1):
    print(f"{i:2d} {r['ko'][5:]} {r['tier']:<8}{r['game'][:38]:<38} | {(r.get('market') or '')[:30]:<30} {r['pick'][:16]:<16} @{r['now']:.2f} p {r['p']:.0%}{' *JP' if r in jp else ''}")
json.dump({"tickets": T, "legs": ok, "all": allv}, open(R + f"booked_jackpot_{D}.json", "w"), indent=1)
