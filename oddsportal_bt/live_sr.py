"""LIVE football: every real game live on SportyBet, live stats from Sportradar (the feed SportyBet settles on, no daily quota).
Flags a leg only when the live stats AND the price agree (UNTESTED rules - every flag is logged to tracking/live_flags.csv to build a record).

  R1 LATE-QUIET UNDER : minute >= 65, both teams together <= 4 shots on target and <= 0.9 dangerous attacks per minute
                        -> match goals Under (current + 1.5), price 1.15..1.60
  R2 DOMINANT, NOT LOSING: one side >= +3 shots on target, dangerous attacks >= 1.6x, minute 30..80, level or ahead
                        -> that side double chance, price 1.15..1.60
  R3 DOMINANT, NOT WINNING: one side >= +4 shots on target, dangerous attacks >= 1.8x, corners ahead, minute 30..75, level or behind,
                        no red card against it -> that side Over (its goals + 0.5), price 1.30..2.10

  python live_sr.py [--book]
"""
import csv, datetime as dt, json, os, re, sys, time
from book_favs import http
from book_batch import book

SR = "https://stats.fn.sportradar.com/sportybet/en/Europe:Berlin/gismo/"
SKIP = re.compile(r"women|u1\d|u2\d|youth|junior|esoccer|srl|simulated|virtual|reserve|friendly|amateur|regional", re.I)
LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tracking", "live_flags.csv")
COLS = ["flagged", "eventId", "league", "game", "minute", "score", "rule", "why", "marketId", "specifier", "outcomeId", "pick", "odds", "code"]


def minute(e):
    if e.get("matchStatus") == "HT": return 45
    m = re.match(r"(\d+)", e.get("playedSeconds") or "")
    return int(m.group(1)) if m else 0


def stats(mid):
    try:
        v = (http(SR + f"match_detailsextended/{mid}")["doc"][0]["data"] or {}).get("values") or {}
    except Exception:
        return None
    g = lambda k: (float(v[k]["value"]["home"] or 0), float(v[k]["value"]["away"] or 0)) if k in v else None
    s = {"sot": g("125"), "soff": g("126"), "cor": g("124"), "da": g("1029"), "red": g("50") or (0, 0)}
    return s if s["sot"] and s["da"] else None


def outcome(ev, mid, spec, want):
    for m in ev.get("markets") or []:
        if str(m["id"]) == mid and (m.get("specifier") or "") == spec and m.get("status", 0) == 0:
            for o in m["outcomes"]:
                if o.get("isActive", 1) and want(o.get("desc") or "") and float(o.get("odds") or 0) > 1:
                    return {"marketId": mid, "specifier": spec, "outcomeId": o["id"], "odds": float(o["odds"]), "pick": f"{m.get('desc')} - {o.get('desc')}"}
    return None


def main():
    now = dt.datetime.now()
    d = http(f"https://www.sportybet.com/api/ng/factsCenter/liveOrPrematchEvents?sportId=sr:sport:1&_t={int(time.time() * 1000)}")
    evs = [{**e, "lg": f"{t.get('categoryName')} - {t.get('name')}"} for t in d["data"] for e in t["events"]]
    real = [e for e in evs if e.get("matchStatus") in ("H1", "HT", "H2") and not SKIP.search(e["lg"] + e["homeTeamName"] + e["awayTeamName"])
            and (e.get("setScore") or "").count(":") == 1]
    print(f"{now:%H:%M} | SportyBet live football {len(evs)} | real-league games in play {len(real)}")
    flags, seen = [], 0
    for e in real:
        mi = minute(e)
        if mi < 30: continue
        s = stats(e["eventId"].split(":")[-1]); time.sleep(0.3)
        if not s: continue
        seen += 1
        hs, as_ = (int(x) for x in e["setScore"].split(":")); cur = hs + as_
        sot, da, cor, red = s["sot"], s["da"], s["cor"] or (0, 0), s["red"]
        txt = f"SOT {sot[0]:.0f}-{sot[1]:.0f} | dang.att {da[0]:.0f}-{da[1]:.0f} | corners {cor[0]:.0f}-{cor[1]:.0f}"
        cand = []
        if mi >= 65 and sum(sot) <= 4 and sum(da) / max(mi, 1) <= 0.9:
            cand.append(("R1 late-quiet", ("18", f"total={cur + 1.5:g}", lambda x: x.startswith("Under")), 1.15, 1.60))
        for side, (a, b) in (("home", (0, 1)), ("away", (1, 0))):
            ahead = (hs - as_) if side == "home" else (as_ - hs)
            dom = lambda dsot, ratio: sot[a] - sot[b] >= dsot and da[a] >= ratio * max(da[b], 1)
            if 30 <= mi <= 80 and ahead >= 0 and dom(3, 1.6):
                dc = "Home or Draw" if side == "home" else "Draw or Away"
                cand.append((f"R2 {side} dominant, not losing", ("10", "", lambda x, dc=dc: x == dc), 1.15, 1.60))
            if 30 <= mi <= 75 and ahead <= 0 and dom(4, 1.8) and cor[a] > cor[b] and red[a] == 0:
                goals = hs if side == "home" else as_
                cand.append((f"R3 {side} dominant, not winning", ("19" if side == "home" else "20", f"total={goals + 0.5:g}", lambda x: x.startswith("Over")), 1.30, 2.10))
        if not cand: continue
        ev = http(f"https://www.sportybet.com/api/ng/factsCenter/event?eventId={e['eventId']}").get("data") or {}
        for rule, (mid, spec, want), lo, hi in cand:
            o = outcome(ev, mid, spec, want)
            if o and lo <= o["odds"] <= hi:
                flags.append({"flagged": f"{now:%Y-%m-%d %H:%M}", "eventId": e["eventId"], "league": e["lg"], "game": f"{e['homeTeamName']} v {e['awayTeamName']}",
                              "minute": mi, "score": e["setScore"], "rule": rule, "why": txt, **o, "now": o["odds"], "code": ""})
                break  # one leg per game
    print(f"checked live stats for {seen} games (30'+) | {len(flags)} aligned football legs")
    flags += other_sports(now)
    for f in flags:
        print(f"  {str(f['minute']):>8} {f['game'][:40]:<40} {f['score']:>5} | {f['rule']:<30} | {f['pick'][:34]:<34} @{f['odds']:.2f} | {f['why']}")
    if flags and "--book" in sys.argv:
        code, odds, n = book(flags)
        for f in flags: f["code"] = code or ""
        print(f"\nBOOKED {code} | {n} legs | odds {odds:,.2f}")
    if flags:
        new = not os.path.exists(LOG)
        with open(LOG, "a", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=COLS, extrasaction="ignore")
            if new: w.writeheader()
            w.writerows(flags)


def other_sports(now):
    """EXPERIMENTAL score/clock rules (no stats edge - the price already sees the score; logged to find out if they hold):
    BK1 basketball: in Q3/Q4 (or the break before Q4), lead >= 15 -> leader wins (incl. OT), 1.08..1.40
    TN1 tennis   : won set 1 and leads set 2 by >= 2 games -> that player wins the match, 1.08..1.40
    HK1 hockey   : in period 2/3 (or a break after p1), total goals <= 2 -> regular-time Under (goals + 2.5), 1.15..1.60
    HK2 hockey   : in period 3 (or the 2nd break), lead >= 2 -> leader wins (incl. OT/pens), 1.08..1.40"""
    out = []
    for sid, sport in ((2, "basketball"), (5, "tennis"), (4, "hockey")):
        try:
            d = http(f"https://www.sportybet.com/api/ng/factsCenter/liveOrPrematchEvents?sportId=sr:sport:{sid}&_t={int(time.time() * 1000)}")
        except Exception:
            continue
        evs = [{**e, "lg": f"{t.get('categoryName')} - {t.get('name')}"} for t in d["data"] for e in t["events"]]
        evs = [e for e in evs if e.get("status") == 1 and not SKIP.search(e["lg"] + e["homeTeamName"] + e["awayTeamName"])
               and (e.get("setScore") or "").count(":") == 1]
        n = 0
        for e in evs:
            hs, as_ = (int(x) for x in e["setScore"].split(":")); st = (e.get("matchStatus") or "").lower()
            lead_side = "Home" if hs > as_ else "Away"
            c = None
            if sport == "basketball" and st in ("q3", "q4", "3rd break") and abs(hs - as_) >= 15:
                c = ("BK1 big lead Q3/Q4", "219", "", lambda x, s=lead_side: x == s, 1.08, 1.40)
            elif sport == "tennis" and e["setScore"] in ("1:0", "0:1") and len(e.get("gameScore") or []) >= 2:
                gh, ga = (int(x) for x in e["gameScore"][-1].split(":"))
                setw = "Home" if hs > as_ else "Away"
                if (gh - ga if setw == "Home" else ga - gh) >= 2:
                    c = ("TN1 set up + break up", "186", "", lambda x, s=setw: x == s, 1.08, 1.40)
            elif sport == "hockey":
                if st in ("period 2", "period 3", "1st break", "2nd break") and hs + as_ <= 2:
                    c = ("HK1 low-score under", "18", f"total={hs + as_ + 2.5:g}", lambda x: x.startswith("Under"), 1.15, 1.60)
                if st in ("period 3", "2nd break") and abs(hs - as_) >= 2:
                    c = ("HK2 two-goal lead p3", "406", "", lambda x, s=lead_side: x == s, 1.08, 1.40)
            if not c: continue
            rule, mid, spec, want, lo, hi = c
            try:
                ev = http(f"https://www.sportybet.com/api/ng/factsCenter/event?eventId={e['eventId']}").get("data") or {}
            except Exception:
                continue
            o = outcome(ev, mid, spec, want)
            if o and lo <= o["odds"] <= hi:
                n += 1
                out.append({"flagged": f"{now:%Y-%m-%d %H:%M}", "eventId": e["eventId"], "league": e["lg"], "game": f"{e['homeTeamName']} v {e['awayTeamName']}",
                            "minute": st, "score": e["setScore"] + (f" ({e['gameScore'][-1]})" if sport == "tennis" else ""), "rule": rule,
                            "why": sport, **o, "now": o["odds"], "code": ""})
        print(f"{sport}: {len(evs)} real games in play | {n} aligned legs")
    return out


if __name__ == "__main__":
    main()
