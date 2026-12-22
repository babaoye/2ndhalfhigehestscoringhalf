"""Read SportyBet's real multibet bonus for a share code (headless Chrome, no login, no money placed).

SportyBet help (Others > Bonuses and Gifts, read 2026-12-20): a bonus is paid on a WON multibet with 2+ qualifying
selections (odds >= 1.2). The rate is "dynamic": it depends on the number of qualifying selections AND the leagues and
markets, from up to 3% (2 selections) to as high as 1,000%. There is no fixed table, so we read it off the betslip.

  python sporty_bonus.py CODE [CODE ...]       odds, max bonus and bonus % for each code
  python sporty_bonus.py probe [market] [outcome desc]
        books test share codes of 2..25 legs of one market (default 52 "2nd half") from upcoming archived games and
        prints the bonus % per leg count -> reports/sporty_bonus_probe_{market}.json
Each run uses a fresh temporary Chrome profile that is deleted afterwards (the user's own Chrome is never touched).
"""
import datetime as dt, gzip, html, json, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path

from book_favs import http

HERE = Path(__file__).parent
ARCH = HERE.parent / "tracking" / "sportybet_archive"
CHROME = next((p for p in (r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                           r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
                           r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe") if Path(p).exists()), None)


def _num(s):
    return float(s.replace(",", "")) if s else None


def read(code, tries=2):
    """{'code', 'odds', 'stake', 'bonus', 'potential', 'bonus_pct'} from the betslip of a share code"""
    for _ in range(tries):
        prof = tempfile.mkdtemp(prefix="sb_chrome_")
        try:
            out = subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={prof}",
                                  "--window-size=1280,2400", "--virtual-time-budget=25000", "--dump-dom",
                                  f"https://www.sportybet.com/ng/?shareCode={code}&c=ng"],
                                 capture_output=True, timeout=120).stdout.decode("utf-8", "replace")
        except subprocess.TimeoutExpired:
            out = ""
        finally:
            shutil.rmtree(prof, ignore_errors=True)  # reset: the temporary profile is removed every time
        t = re.sub(r"<style.*?</style>|<script.*?</script>", "", out, flags=re.S)
        L = [x.strip() for x in html.unescape(re.sub(r"<[^>]+>", "\n", t)).split("\n") if x.strip()]
        def after(label):
            for i, x in enumerate(L):
                if x.lower() == label.lower() and i + 1 < len(L) and re.fullmatch(r"[\d,]+(\.\d+)?", L[i + 1]):
                    return _num(L[i + 1])
        odds, stake, bonus, pot = after("Odds"), after("Total Stake"), after("Max bonus"), after("Potential Win")
        if odds and stake:
            win = odds * stake
            return {"code": code, "odds": odds, "stake": stake, "bonus": bonus or 0.0, "potential": pot,
                    "bonus_pct": round((bonus or 0.0) / win, 4)}
        time.sleep(3)
    return {"code": code, "error": "betslip not read (games started or page changed)"}


def share(sel):
    for _ in range(3):
        try:
            c = (http("https://www.sportybet.com/api/ng/orders/share", data=json.dumps({"selections": sel}).encode())
                 .get("data") or {}).get("shareCode")
            if c:
                return c
        except Exception:
            pass
        time.sleep(3)


def upcoming(mid, desc, min_lead_min=40):
    """legs of market mid / outcome desc from the newest archive snapshot whose games start later"""
    now = time.time() + min_lead_min * 60
    best = {}
    for f in sorted(ARCH.glob("*/*_football.jsonl.gz"))[-3:]:
        with gzip.open(f, "rt", encoding="utf-8") as fh:
            for line in fh:
                g = json.loads(line)
                if (g.get("start") or 0) / 1000 < now:
                    continue
                for m in g.get("markets") or []:
                    if m["id"] != mid:
                        continue
                    for o in m.get("outcomes") or []:
                        if o["desc"] == desc and o.get("odds") and float(o["odds"]) >= 1.2:
                            best[g["eventId"]] = {"eventId": g["eventId"], "marketId": mid, "specifier": m.get("specifier") or "",
                                                  "outcomeId": o["id"], "odds": float(o["odds"]), "tour": g.get("tour"),
                                                  "start": g["start"]}
    return sorted(best.values(), key=lambda r: r["start"])


def probe(mid="52", desc="2nd half"):
    legs = upcoming(mid, desc)
    print(f"{len(legs)} upcoming legs of market {mid} '{desc}'")
    rows = []
    for n in (2, 3, 4, 5, 6, 8, 10, 12, 15, 20, 25):
        if n > len(legs):
            break
        sel = [{k: r[k] for k in ("eventId", "marketId", "specifier", "outcomeId")} for r in legs[:n]]
        code = share(sel)
        if not code:
            print(f"  {n:2d} legs: booking failed"); continue
        r = read(code)
        r["legs"] = n
        rows.append(r)
        print(f"  {n:2d} legs  code {code}  odds {r.get('odds')}  bonus {r.get('bonus_pct', 0):.1%}  {r.get('error', '')}")
        time.sleep(2)
    out = HERE / "reports" / f"sporty_bonus_probe_{mid}.json"
    out.write_text(json.dumps({"market": mid, "outcome": desc, "checked": dt.datetime.now().isoformat(timespec="minutes"),
                               "rows": rows}, indent=1), encoding="utf-8")
    print("->", out)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "probe":
        probe(*(a[1:3] if len(a) >= 3 else a[1:2] or ["52"]), *([] if len(a) >= 3 else (["2nd half"] if len(a) <= 2 and (len(a) < 2 or a[1] == "52") else [])))
    else:
        for c in a:
            print(read(c))
