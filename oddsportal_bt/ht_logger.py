"""Halftime price logger (user request 2026-12-23): every live football game that SportyBet shows at HALFTIME with
0-0, 1-0 or 0-1 is saved once, with SportyBet's full live market list and Sportradar's 1st-half stats.

Why: the Flashscore (110k games) and Sportradar (21k games) backtests agree on the real 2nd-half rates at HT 0-0 / 1 goal
(reports/hsh_flashscore_bt.txt: e.g. HT 0-0 -> 2H Over 0.5 = 2H Highest Scoring Half ~74%, 1H xG >= 1.5 ~82-83%), but we
have NO SportyBet halftime prices, so nothing says whether those rates pay at SportyBet. After 2-3 weeks this file gives
a real backtest: our filter's win rate vs SportyBet's own live price on the same games.

Saves:
  tracking/ht_live/ht_{date}.jsonl.gz  one JSON line per game: SportyBet event + all live markets + Sportradar stats doc
  tracking/ht_live/ht_log.csv          one row per game: key prices (52 HSH, 90 2H totals, 91/92 2H team totals),
                                       1st-half shots / SOT / corners / dangerous attacks / reds, then the result
Run every 5 minutes (Windows task "SportyBet halftime logger", setup_schedules.ps1); halftime lasts ~15 minutes.
Each run also fills the 2nd-half result (Sportradar match_info) for logged games that have finished.

  python ht_logger.py            log games at halftime now + settle finished ones
  python ht_logger.py --test=DIR  check the code path: logs halftime games with ANY score into DIR (not the real log)
  python ht_logger.py status     games logged / settled, with 2H-goal rate and price per HT score
"""
import csv, datetime as dt, gzip, json, os, re, sys, time
from book_favs import http

SR = "https://stats.fn.sportradar.com/sportybet/en/Europe:Berlin/gismo/"
DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tracking", "ht_live")
LOG = os.path.join(DIR, "ht_log.csv")
TEST = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--test=")), None)  # --test=DIR: any HT score, saved to DIR
if TEST:
    DIR, LOG = TEST, os.path.join(TEST, "ht_log.csv")
SKIP = re.compile(r"esoccer|srl|simulated|virtual|e-football|efootball", re.I)  # every real game, women/youth included (league kept)
COLS = ["logged", "eventId", "league", "game", "ko", "ht_score", "status_seen",
        "hsh_1h", "hsh_2h", "hsh_eq", "h2_o05", "h2_u05", "h2_o15", "h2_u15", "h2_o25", "h2_u25",
        "h2_home_o05", "h2_away_o05", "ft_next_over", "ft_next_line",
        "shots_1h", "sot_1h", "corners_1h", "dang_att_1h", "red_1h",
        "g2", "ft_score", "hsh_result", "settled"]


def price(ev, mid, spec, desc):
    for m in ev.get("markets") or []:
        if str(m.get("id")) == mid and (m.get("specifier") or "") == spec:
            for o in m.get("outcomes") or []:
                if o.get("desc") == desc and o.get("isActive", 1) and m.get("status", 0) == 0:
                    return o.get("odds")
    return ""


def sr_stats(mid):
    try:
        d = http(SR + f"match_detailsextended/{mid}")["doc"][0]["data"] or {}
    except Exception:
        return None, {}
    v = d.get("values") or {}
    def tot(k):
        try:
            return float(v[k]["value"]["home"] or 0) + float(v[k]["value"]["away"] or 0)
        except Exception:
            return ""
    shots = tot("goalattempts")
    if shots == "":
        s = [tot(k) for k in ("125", "126", "171")]
        shots = sum(s) if all(x != "" for x in s) else ""
    return d, {"shots_1h": shots, "sot_1h": tot("125"), "corners_1h": tot("124"), "dang_att_1h": tot("1029"), "red_1h": tot("50")}


def load():
    if not os.path.exists(LOG):
        return []
    with open(LOG, encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def save(rows):
    os.makedirs(DIR, exist_ok=True)
    tmp = LOG + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLS, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
    os.replace(tmp, LOG)


def log_now(rows):
    have = {r["eventId"] for r in rows}
    d = http(f"https://www.sportybet.com/api/ng/factsCenter/liveOrPrematchEvents?sportId=sr:sport:1&_t={int(time.time() * 1000)}")
    evs = [{**e, "lg": f"{t.get('categoryName')} - {t.get('name')}"} for t in d.get("data") or [] for e in t["events"]]
    ht = [e for e in evs if e.get("matchStatus") == "HT" and e["eventId"] not in have
          and ((e.get("setScore") or "") in ("0:0", "1:0", "0:1") or TEST) and not SKIP.search(e["lg"] + e["homeTeamName"] + e["awayTeamName"])]
    now = dt.datetime.now()
    print(f"{now:%Y-%m-%d %H:%M} | live football {len(evs)} | at halftime {sum(e.get('matchStatus') == 'HT' for e in evs)} | new 0-0/1-0/0-1 to log {len(ht)}")
    if not ht:
        return 0
    os.makedirs(DIR, exist_ok=True)
    n = 0
    with gzip.open(os.path.join(DIR, f"ht_{now:%Y-%m-%d}.jsonl.gz"), "at", encoding="utf-8") as gz:
        for e in ht:
            try:
                ev = http(f"https://www.sportybet.com/api/ng/factsCenter/event?eventId={e['eventId']}").get("data") or {}
            except Exception:
                ev = {}
            if not ev.get("markets"):
                continue
            doc, st = sr_stats(e["eventId"].split(":")[-1]); time.sleep(0.3)
            sc = e["setScore"]; cur = sum(int(x) for x in sc.split(":"))
            gz.write(json.dumps({"saved": int(time.time()), "eventId": e["eventId"], "league": e["lg"], "score": sc,
                                 "status": ev.get("matchStatus"), "markets": ev.get("markets"), "sr_stats": doc}) + "\n")
            r = {"logged": f"{now:%Y-%m-%d %H:%M}", "eventId": e["eventId"], "league": e["lg"],
                 "game": f"{e['homeTeamName']} v {e['awayTeamName']}",
                 "ko": dt.datetime.fromtimestamp(e["estimateStartTime"] / 1000).strftime("%Y-%m-%d %H:%M"),
                 "ht_score": sc, "status_seen": ev.get("matchStatus") or "HT",
                 "hsh_1h": price(ev, "52", "", "1st half"), "hsh_2h": price(ev, "52", "", "2nd half"), "hsh_eq": price(ev, "52", "", "Equal"),
                 "h2_home_o05": price(ev, "91", "total=0.5", "Over 0.5"), "h2_away_o05": price(ev, "92", "total=0.5", "Over 0.5"),
                 "ft_next_line": f"{cur + 0.5:g}", "ft_next_over": price(ev, "18", f"total={cur + 0.5:g}", f"Over {cur + 0.5:g}"), **st}
            for ln in ("0.5", "1.5", "2.5"):
                k = ln.replace(".", "")
                r[f"h2_o{k}"] = price(ev, "90", f"total={ln}", f"Over {ln}")
                r[f"h2_u{k}"] = price(ev, "90", f"total={ln}", f"Under {ln}")
            rows.append(r); n += 1
            print(f"  {sc} {r['game'][:40]:<40} | HSH 2nd {r['hsh_2h'] or '-':>5} | 2H O0.5 {r['h2_o05'] or '-':>5} O1.5 {r['h2_o15'] or '-':>5}"
                  f" | 1H shots {r['shots_1h']} SOT {r['sot_1h']} corners {r['corners_1h']}")
    return n


def settle(rows, cap=60):
    """Fill the 2nd-half goals from Sportradar match_info once the game has ended (regular time: periods ft - p1)."""
    cut = (dt.datetime.now() - dt.timedelta(hours=2)).strftime("%Y-%m-%d %H:%M")
    k = 0
    for r in rows:
        if r.get("settled") or r["logged"] > cut or k >= cap:
            continue
        k += 1
        try:
            m = (http(SR + f"match_info/{r['eventId'].split(':')[-1]}")["doc"][0]["data"] or {}).get("match") or {}
        except Exception:
            continue
        S = m.get("status") or {}
        st = S.get("name") or ""
        if st in ("Postponed", "Cancelled", "Abandoned", "Interrupted"):
            r["settled"], r["hsh_result"] = f"{dt.datetime.now():%Y-%m-%d}", st; continue
        P = m.get("periods") or {}
        ended = (S.get("shortName") or "") in ("END", "AET", "AP") or int(S.get("_id") or 0) >= 100  # as sr_results.py
        if "p1" not in P or "ft" not in P or not ended:
            continue
        g1 = P["p1"]["home"] + P["p1"]["away"]; g2 = P["ft"]["home"] + P["ft"]["away"] - g1
        r["g2"], r["ft_score"] = g2, f"{P['ft']['home']}:{P['ft']['away']}"
        r["hsh_result"] = "2nd half" if g2 > g1 else "1st half" if g1 > g2 else "Equal"
        r["settled"] = f"{dt.datetime.now():%Y-%m-%d}"
        time.sleep(0.2)
    return k


def status(rows):
    print(f"{len(rows)} halftime games logged, {sum(bool(r['g2']) for r in rows)} settled")
    for sc in ("0:0", "1:0", "0:1"):
        S = [r for r in rows if r["ht_score"] == sc and r["g2"] != ""]
        if not S:
            continue
        w = sum(int(r["g2"]) >= 1 for r in S)
        p = [float(r["h2_o05"]) for r in S if r["h2_o05"]]
        h = [float(r["hsh_2h"]) for r in S if r["hsh_2h"]]
        print(f"  HT {sc}: n={len(S)} | 2H goal {w / len(S):.1%} | avg SportyBet 2H O0.5 {sum(p) / len(p) if p else 0:.2f} (n={len(p)})"
              f" | avg HSH '2nd half' {sum(h) / len(h) if h else 0:.2f} (n={len(h)})")


if __name__ == "__main__":
    LOGF = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--log=")), None)  # scheduled run (pythonw, no window)
    if LOGF:
        sys.stdout = sys.stderr = open(LOGF, "a", encoding="utf-8", buffering=1)
    rows = load()
    if sys.argv[1:2] == ["status"]:
        status(rows)
    else:
        n = log_now(rows)
        k = settle(rows)
        save(rows)
        print(f"logged {n} new | checked {k} older games for results | {len(rows)} in log")
