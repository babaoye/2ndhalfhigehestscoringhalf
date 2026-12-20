"""Settle SportyBet football outcomes from Sportradar result documents (docs/PLAN.md step 1).

SportyBet prices come from Sportradar and SportyBet eventId = sr:match:N, so the Sportradar match_info, match_timeline
and match_detailsextended docs (saved by sr_results.py and collect_sr_history.py) hold everything needed to settle a
football market. Rules that have not been checked against SportyBet's own results return None ("unknown") instead
of a guess: an unknown outcome is left out of every audit, never counted as a win or a loss.

  state = football_state(info, timeline, stats)     # info may be None when only a backfill fixture is held
  res = settle(market_id, specifier, outcome_desc, state, home_name, away_name)
      -> "W" won, "L" lost, "V" void (stake back), "HW"/"HL" half won/lost (quarter lines), None unknown
  ret(res, odds) -> money back per 1 staked

Verified against SportyBet's own settlements with validate_settle.py (tracking/picks_log.csv).
"""
import re

# ---------------------------------------------------------------- state from Sportradar docs
STAT_NAMES = {"Corner kicks": "corners", "Shots on target": "sot", "Shots off target": "soff", "Shots blocked": "sblk",
              "Goal attempts": "shots", "Offsides": "offsides", "Fouls": "fouls", "Goal kicks": "goalkicks",
              "Throw-ins": "throwins", "Saves": "saves", "Substitutions": "subs", "Yellow cards": "yellow",
              "Red cards": "red", "Yellow/red cards": "yellowred", "Free kicks": "freekicks"}


def _num(x):
    try:
        return int(x)
    except (TypeError, ValueError):
        return None


def football_state(info=None, timeline=None, stats=None, fixture=None):
    """dict with ft/p1/p2 scores, ordered goals and team stats (ft and p1/p2) or None when the score is unknown"""
    m = (info or {}).get("match") or (timeline or {}).get("match") or {}
    per = m.get("periods") or (fixture or {}).get("periods") or {}
    ft, p1 = per.get("ft"), per.get("p1")
    if not ft or ft.get("home") is None:
        res = m.get("result") or (fixture or {}).get("result") or {}
        if res.get("home") is None or per.get("ot") or per.get("ap"):
            return None
        ft = res
    s = {"ft": (ft["home"], ft["away"])}
    if p1 and p1.get("home") is not None:
        s["p1"] = (p1["home"], p1["away"])
        s["p2"] = (s["ft"][0] - s["p1"][0], s["ft"][1] - s["p1"][1])
    # goals in order from the timeline: (minute, injurytime, team)
    goals = []
    for e in (timeline or {}).get("events") or []:
        if e.get("type") == "goal" and not e.get("disabled"):
            goals.append((e.get("time") or 0, e.get("injurytime") or 0, e.get("team"), e.get("seconds") or 0))
    goals.sort(key=lambda g: g[3])
    hg, ag = sum(g[2] == "home" for g in goals), sum(g[2] == "away" for g in goals)
    if timeline is not None and (hg, ag) == s["ft"]:
        s["goals"] = goals  # only trusted when it adds up to the regular-time score
    corners = [e for e in (timeline or {}).get("events") or [] if e.get("type") == "corner" and not e.get("disabled")]
    # team stats
    st = {}
    vals = (stats or {}).get("values") or {}
    for k, v in vals.items():
        name = STAT_NAMES.get(v.get("name"))
        val = v.get("value") or {}
        if not name:
            continue
        h, a = val.get("home"), val.get("away")
        if isinstance(h, str) and "/" in h and isinstance(a, str) and "/" in a:
            hh, aa = h.split("/"), a.split("/")
            if len(hh) == 2 and len(aa) == 2 and all(_num(x) is not None for x in hh + aa):
                st.setdefault(name, {})["p1"] = (int(hh[0]), int(aa[0]))
                st[name]["p2"] = (int(hh[1]), int(aa[1]))
        elif _num(h) is not None and _num(a) is not None:
            st.setdefault(name, {})["ft"] = (int(h), int(a))
    for name, d in st.items():
        if "ft" not in d and "p1" in d:
            d["ft"] = (d["p1"][0] + d["p2"][0], d["p1"][1] + d["p2"][1])
    s["stats"] = st
    if corners and "corners" in st and len(corners) == sum(st["corners"].get("ft", (-1, -1))):
        s["corner_seq"] = [(c.get("seconds") or 0, c.get("team"), c.get("time") or 0) for c in corners]
    return s


# ---------------------------------------------------------------- helpers
def _ou(desc, value, line=None):
    """Over/Under on value. desc 'Over 2.5' / 'Under 2'; quarter lines settle half-half"""
    mm = re.match(r"\s*(Over|Under)\s*([\d.]+)?", desc, re.I)
    if not mm:
        return None
    side = mm.group(1).lower()
    ln = float(line if line is not None else mm.group(2)) if (line is not None or mm.group(2)) else None
    if ln is None or value is None:
        return None
    frac = round(ln * 4) % 4
    if frac in (1, 3):  # quarter line: split stake on ln-0.25 and ln+0.25
        a, b = _ou(desc, value, ln - 0.25), _ou(desc, value, ln + 0.25)
        return _combine(a, b)
    if value == ln:
        return "V"
    over = value > ln
    return "W" if over == (side == "over") else "L"


def _combine(a, b):
    if a is None or b is None:
        return None
    if a == b:
        return a
    pair = {a, b}
    if pair == {"W", "V"}:
        return "HW"
    if pair == {"L", "V"}:
        return "HL"
    return None


def _x12(h, a):
    return "Home" if h > a else "Away" if a > h else "Draw"


def _1x2(desc, h, a):
    d = desc.strip().lower()
    r = _x12(h, a).lower()
    if d in ("home", "draw", "away", "1", "x", "2"):
        d = {"1": "home", "x": "draw", "2": "away"}.get(d, d)
        return "W" if d == r else "L"
    return None


def _dc(desc, h, a):
    parts = [p.strip().lower() for p in re.split(r"\s+or\s+|/", desc)]
    if len(parts) != 2 or not set(parts) <= {"home", "draw", "away"}:
        return None
    return "W" if _x12(h, a).lower() in parts else "L"


def _yes(desc, cond):
    d = desc.strip().lower()
    if d in ("yes", "y"):
        return "W" if cond else "L"
    if d in ("no", "n"):
        return "L" if cond else "W"
    return None


def _range(desc, v):
    """'0', '3+', '1-2', '1-5+', '7+' (inclusive)"""
    d = desc.strip()
    if v is None:
        return None
    if d.lower() in ("no goal", "none"):
        return "W" if v == 0 else "L"
    mm = re.fullmatch(r"(\d+)\+", d)
    if mm:
        return "W" if v >= int(mm.group(1)) else "L"
    mm = re.fullmatch(r"(\d+)-(\d+)(\+?)", d)
    if mm:
        lo, hi, plus = int(mm.group(1)), int(mm.group(2)), mm.group(3)
        return "W" if v >= lo and (plus or v <= hi) else "L"
    mm = re.fullmatch(r"\d+", d)
    if mm:
        return "W" if v == int(d) else "L"
    return None


def _score_of(s, scope):
    return s.get(scope)


def _team_val(pair, who):
    return None if pair is None else pair[0] if who == "home" else pair[1] if who == "away" else pair[0] + pair[1]


def _spec(spec, key):
    mm = re.search(rf"(?:^|\|){key}=([^|]+)", spec or "")
    return mm.group(1) if mm else None


def _ah(desc, h, a):
    """Asian handicap 2-way: 'Home (-1.5)' / 'Away (+0.25)'"""
    mm = re.match(r"\s*(Home|Away)\s*\(([-+]?[\d.]+)\)", desc, re.I)
    if not mm:
        return None
    side, ln = mm.group(1).lower(), float(mm.group(2))
    diff = (h - a) if side == "home" else (a - h)
    if round(ln * 4) % 2:  # quarter line
        return _combine(_ah_one(diff, ln - 0.25), _ah_one(diff, ln + 0.25))
    return _ah_one(diff, ln)


def _ah_one(diff, ln):
    x = diff + ln
    return "W" if x > 0 else "L" if x < 0 else "V"


def _eh(desc, spec, h, a):
    """3-way European handicap hcp=a:b (home gets +a, away gets +b): 'Home (0:1)'"""
    hcp = _spec(spec, "hcp")
    mm = re.match(r"(\d+):(\d+)", hcp or "")
    d = re.match(r"\s*(Home|Draw|Away)", desc, re.I)
    if not mm or not d:
        return None
    return _1x2(d.group(1), h + int(mm.group(1)), a + int(mm.group(2)))


# ---------------------------------------------------------------- market tables
# goals over/under: market -> (scope, who)
GOAL_OU = {"18": ("ft", "both"), "19": ("ft", "home"), "20": ("ft", "away"), "68": ("p1", "both"), "69": ("p1", "home"),
           "70": ("p1", "away"), "90": ("p2", "both"), "91": ("p2", "home"), "92": ("p2", "away")}
# team-stat over/under: market -> (stat, scope, who)
STAT_OU = {
    "166": ("corners", "ft", "both"), "900300": ("corners", "ft", "home"), "900301": ("corners", "ft", "away"),
    "177": ("corners", "p1", "both"), "900302": ("corners", "p1", "home"), "900303": ("corners", "p1", "away"),
    "900394": ("shots", "ft", "both"), "900552": ("shots", "ft", "home"), "900553": ("shots", "ft", "away"),
    "900556": ("shots", "p1", "both"), "900679": ("shots", "p1", "home"), "900678": ("shots", "p1", "away"),
    "900393": ("sot", "ft", "both"), "900546": ("sot", "ft", "home"), "900547": ("sot", "ft", "away"),
    "900550": ("sot", "p1", "both"), "900654": ("sot", "p1", "home"), "900655": ("sot", "p1", "away"),
    "900396": ("offsides", "ft", "both"), "900568": ("offsides", "ft", "home"), "900569": ("offsides", "ft", "away"),
    "900580": ("offsides", "p1", "both"), "900674": ("offsides", "p1", "home"), "900675": ("offsides", "p1", "away"),
    "900342": ("fouls", "ft", "both"), "900544": ("fouls", "ft", "home"), "900545": ("fouls", "ft", "away"),
    "900541": ("fouls", "p1", "both"), "900686": ("fouls", "p1", "home"), "900687": ("fouls", "p1", "away"),
    "900622": ("goalkicks", "ft", "both"), "900623": ("goalkicks", "ft", "home"), "900624": ("goalkicks", "ft", "away"),
    "900661": ("goalkicks", "p1", "both"), "900638": ("goalkicks", "p1", "home"), "900639": ("goalkicks", "p1", "away"),
    "900769": ("throwins", "ft", "both"), "900778": ("throwins", "ft", "home"), "900779": ("throwins", "ft", "away"),
    "900782": ("throwins", "p1", "both"), "900795": ("throwins", "p1", "home"), "900796": ("throwins", "p1", "away"),
    "900609": ("saves", "ft", "both"), "900669": ("saves", "p1", "both"), "900633": ("saves", "p1", "home"),
    "900634": ("saves", "p1", "away"),
    "900537": ("subs", "ft", "both"), "900538": ("subs", "p1", "both"),
}
STAT_1X2 = {"162": ("corners", "ft"), "173": ("corners", "p1"), "900320": ("shots", "ft"), "900680": ("shots", "p1"),
            "900318": ("sot", "ft"), "900652": ("sot", "p1"), "900570": ("offsides", "ft"), "900670": ("offsides", "p1"),
            "900539": ("fouls", "ft"), "900647": ("fouls", "p1"), "900780": ("throwins", "ft"),
            "900791": ("throwins", "p1"), "900629": ("goalkicks", "ft"), "900663": ("goalkicks", "p1"),
            "900610": ("saves", "ft"), "900666": ("saves", "p1")}
STAT_RANGE = {"169": ("corners", "ft", "both"), "170": ("corners", "ft", "home"), "171": ("corners", "ft", "away"),
              "182": ("corners", "p1", "both"), "180": ("corners", "p1", "home"), "181": ("corners", "p1", "away")}
STAT_AH = {"165": ("corners", "ft"), "176": ("corners", "p1")}
STAT_OE = {"172": ("corners", "ft"), "183": ("corners", "p1")}
X12 = {"1": "ft", "60": "p1", "83": "p2"}
DC = {"10": "ft", "63": "p1", "85": "p2"}
DNB = {"11": "ft", "64": "p1", "86": "p2"}
GG = {"29": "ft", "75": "p1", "95": "p2"}
CLEAN = {"31": ("ft", "home"), "32": ("ft", "away"), "76": ("p1", "home"), "77": ("p1", "away"),
         "96": ("p2", "home"), "97": ("p2", "away")}
NIL = {"33": ("ft", "home"), "34": ("ft", "away"), "900036": ("p1", "home"), "900037": ("p1", "away"),
       "900038": ("p2", "home"), "900052": ("p2", "away")}
EXACT = {"21": ("ft", "both"), "71": ("p1", "both"), "93": ("p2", "both"), "23": ("ft", "home"), "24": ("ft", "away"),
         "25": ("ft", "both"), "450001": ("ft", "both"), "450002": ("ft", "home"), "450003": ("ft", "away"),
         "810001": ("p1", "both"), "548": ("ft", "both"), "549": ("ft", "home"), "550": ("ft", "away"),
         "552": ("p1", "both"), "553": ("p2", "both")}
EXCLUDED = {"450004": ("ft", "both"), "450005": ("ft", "home"), "450006": ("ft", "away"), "810002": ("p1", "both")}
CS = {"45": "ft", "41": "ft", "900053": "ft", "81": "p1", "98": "p2"}
OE = {"26": ("ft", "both"), "74": ("p1", "both"), "94": ("p2", "both"), "27": ("ft", "home"), "28": ("ft", "away"),
      "900032": ("p1", "home"), "900031": ("p1", "away"), "900029": ("p2", "home"), "900030": ("p2", "away")}
EH = {"14": "ft", "65": "p1", "87": "p2"}
AH = {"16": "ft", "66": "p1", "88": "p2"}
FIRST_GOAL = {"8": "ft", "62": "p1", "84": "p2"}
# combos: market -> list of (part kind, scope) for the parts split on ' & '
COMBO = {"37": [("1x2", "ft"), ("ou", "ft")], "547": [("dc", "ft"), ("ou", "ft")], "35": [("1x2", "ft"), ("gg", "ft")],
         "546": [("dc", "ft"), ("gg", "ft")], "36": [("ou", "ft"), ("gg", "ft")], "78": [("1x2", "p1"), ("gg", "p1")],
         "79": [("1x2", "p1"), ("ou", "p1")], "542": [("dc", "p1"), ("gg", "p1")], "543": [("1x2", "p2"), ("gg", "p2")],
         "544": [("1x2", "p2"), ("ou", "p2")], "545": [("dc", "p2"), ("gg", "p2")], "540": [("dc", "ft"), ("gg", "p1")],
         "541": [("dc", "ft"), ("gg", "p2")], "818": [("htft", None), ("ou", "ft")],
         "819": [("htft", None), ("ou", "p1")], "820": [("htft", None), ("exact", "ft")],
         "900042": [("dc", "p1"), ("ou", "p1")], "900043": [("dc", "p2"), ("ou", "p2")]}
# markets whose rules are not checked yet (bookings, early payout, tackles, woodwork, player markets): left unknown
UNVERIFIED = {"60200", "60100", "60210", "60110", "136", "137", "138", "139", "142", "143", "144", "149", "150", "151",
              "152", "155", "156", "157", "900304", "900305", "900306", "900307", "900312", "146", "147", "148", "159",
              "160", "161", "900614", "900615", "900616", "900617", "900618", "900619", "900620", "900756", "900834",
              "900986", "900987", "900606", "46"}


def _htft(desc, s, home, away):
    """'Home/Draw' or with team names 'Brighton/draw'"""
    if "p1" not in s:
        return None
    parts = desc.split("/")
    if len(parts) != 2:
        return None
    def norm(x):
        x = x.strip().lower()
        if x in ("home", "1") or (home and x == home.lower()):
            return "home"
        if x in ("away", "2") or (away and x == away.lower()):
            return "away"
        if x in ("draw", "x"):
            return "draw"
        return None
    a, b = norm(parts[0]), norm(parts[1])
    if not a or not b:
        return None
    ok = _x12(*s["p1"]).lower() == a and _x12(*s["ft"]).lower() == b
    return "W" if ok else "L"


def _part(kind, scope, desc, s, spec, home, away):
    sc = s.get(scope) if scope else None
    if kind != "htft" and sc is None:
        return None
    if kind == "1x2":
        return _1x2(desc, *sc)
    if kind == "dc":
        return _dc(desc, *sc)
    if kind == "gg":
        return _yes(desc, sc[0] > 0 and sc[1] > 0)
    if kind == "ou":
        return _ou(desc, sc[0] + sc[1], _spec(spec, "total") if not re.search(r"[\d.]+", desc) else None)
    if kind == "exact":
        return _range(desc, sc[0] + sc[1])
    if kind == "htft":
        return _htft(desc, s, home, away)
    return None


def _streak(goals, who, k):
    run, prev = 0, None
    for g in goals:
        run = run + 1 if g[2] == prev else 1
        prev = g[2]
        if run >= k and (who == "any" or who == g[2]):
            return True
    return False


def _lead(goals, who, k):
    h = a = 0
    for g in goals:
        h += g[2] == "home"
        a += g[2] == "away"
        if (who in ("any", "home") and h - a >= k) or (who in ("any", "away") and a - h >= k):
            return True
    return False


# ---------------------------------------------------------------- main entry
def settle(mid, spec, desc, s, home=None, away=None):
    mid = str(mid)
    if s is None or desc is None or mid in UNVERIFIED:
        return None
    ft = s["ft"]
    st = s.get("stats") or {}
    try:
        if mid in GOAL_OU:
            scope, who = GOAL_OU[mid]
            return _ou(desc, _team_val(s.get(scope), who), _spec(spec, "total"))
        if mid in X12:
            sc = s.get(X12[mid])
            return sc and _1x2(desc, *sc)
        if mid in DC:
            sc = s.get(DC[mid])
            return sc and _dc(desc, *sc)
        if mid in DNB:
            sc = s.get(DNB[mid])
            if not sc:
                return None
            return "V" if sc[0] == sc[1] else _1x2(desc, *sc)
        if mid == "12":  # home no bet: void on home win
            return "V" if ft[0] > ft[1] else _1x2(desc, *ft)
        if mid == "13":
            return "V" if ft[1] > ft[0] else _1x2(desc, *ft)
        if mid in GG:
            sc = s.get(GG[mid])
            return sc and _yes(desc, sc[0] > 0 and sc[1] > 0)
        if mid == "60000":
            return _yes(desc, ft[0] >= 2 and ft[1] >= 2)
        if mid in CLEAN:
            scope, who = CLEAN[mid]
            sc = s.get(scope)
            return sc and _yes(desc, (sc[1] if who == "home" else sc[0]) == 0)
        if mid in NIL:
            scope, who = NIL[mid]
            sc = s.get(scope)
            if not sc:
                return None
            won = sc[0] > 0 and sc[1] == 0 if who == "home" else sc[1] > 0 and sc[0] == 0
            return _yes(desc, won)
        if mid in EXACT:
            scope, who = EXACT[mid]
            return _range(desc, _team_val(s.get(scope), who))
        if mid in EXCLUDED:
            scope, who = EXCLUDED[mid]
            r = _range(desc, _team_val(s.get(scope), who))
            return None if r is None else "L" if r == "W" else "W"
        if mid in CS:
            sc = s.get(CS[mid])
            if not sc:
                return None
            d = desc.strip()
            if re.fullmatch(r"\d+:\d+", d):
                return "W" if d == f"{sc[0]}:{sc[1]}" else "L"
            return None  # 'Other' needs the market's full list
        if mid == "551":
            d = desc.strip().lower()
            sc = f"{ft[0]}:{ft[1]}"
            if d == "draw":
                return "W" if ft[0] == ft[1] else "L"
            if re.fullmatch(r"[\d:, or]+", d):
                return "W" if sc in re.findall(r"\d+:\d+", d) else "L"
            return None
        if mid == "47":
            return _htft(desc, s, home, away)
        if mid == "15":
            d = desc.strip().lower()
            if d == "draw":
                return "W" if ft[0] == ft[1] else "L"
            mm = re.match(r"(home|away) by (\d+)(\+?)", d)
            if not mm:
                return None
            m = (ft[0] - ft[1]) if mm.group(1) == "home" else (ft[1] - ft[0])
            k = int(mm.group(2))
            return "W" if (m >= k if mm.group(3) else m == k) else "L"
        if mid in OE:
            scope, who = OE[mid]
            v = _team_val(s.get(scope), who)
            if v is None:
                return None
            d = desc.strip().lower()
            return "W" if (d == "odd") == (v % 2 == 1) else "L" if d in ("odd", "even") else None
        if mid == "30":
            d = desc.strip().lower()
            r = {(False, False): "none", (True, False): "only home", (False, True): "only away",
                 (True, True): "both teams"}[(ft[0] > 0, ft[1] > 0)]
            return "W" if d == r else "L" if d in ("none", "only home", "only away", "both teams") else None
        if mid in EH:
            sc = s.get(EH[mid])
            return sc and _eh(desc, spec, *sc)
        if mid in AH:
            sc = s.get(AH[mid])
            return sc and _ah(desc, *sc)
        if mid in COMBO:
            parts = [p.strip() for p in desc.split(" & ")]
            kinds = COMBO[mid]
            if len(parts) != len(kinds):
                return None
            rs = [_part(k, sc, p, s, spec, home, away) for (k, sc), p in zip(kinds, parts)]
            if any(r is None or r not in ("W", "L") for r in rs):
                return None
            return "W" if all(r == "W" for r in rs) else "L"
        if mid in ("52", "53", "54"):
            if "p1" not in s:
                return None
            who = {"52": "both", "53": "home", "54": "away"}[mid]
            a, b = _team_val(s["p1"], who), _team_val(s["p2"], who)
            r = "1st half" if a > b else "2nd half" if b > a else "equal"
            d = desc.strip().lower()
            return "W" if d == r else "L" if d in ("1st half", "2nd half", "equal") else None
        if mid == "55":
            if "p1" not in s:
                return None
            y = lambda sc: "Yes" if sc[0] > 0 and sc[1] > 0 else "No"
            return "W" if desc.strip().lower() == f"{y(s['p1'])}/{y(s['p2'])}".lower() else "L"
        if mid in ("56", "57"):
            if "p1" not in s:
                return None
            i = 0 if mid == "56" else 1
            return _yes(desc, s["p1"][i] > 0 and s["p2"][i] > 0)
        if mid == "900984":
            return "p1" in s and _yes(desc, sum(s["p1"]) > 0 and sum(s["p2"]) > 0) or None
        if mid == "900027":
            if "p1" not in s:
                return None
            return _yes(desc, min(s["p1"]) > 0 and min(s["p2"]) > 0)
        if mid in ("58", "59"):
            if "p1" not in s:
                return None
            ln = float(_spec(spec, "total") or 1.5)
            cond = (sum(s["p1"]) > ln and sum(s["p2"]) > ln) if mid == "58" else (sum(s["p1"]) < ln and sum(s["p2"]) < ln)
            return _yes(desc, cond)
        if mid in ("48", "49", "50", "51"):
            if "p1" not in s:
                return None
            i = 0 if mid in ("48", "50") else 1
            w1 = s["p1"][i] > s["p1"][1 - i]
            w2 = s["p2"][i] > s["p2"][1 - i]
            return _yes(desc, (w1 and w2) if mid in ("48", "49") else (w1 or w2))
        if mid in ("854", "855", "856", "857", "858", "859"):
            side = {"854": "Home", "855": "Home", "856": "Draw", "857": "Draw", "858": "Away", "859": "Away"}[mid]
            ln = float(_spec(spec, "total") or 2.5)
            tot = ft[0] + ft[1]
            ou = tot > ln if mid in ("854", "856", "858") else tot < ln
            return _yes(desc, _x12(*ft) == side or ou)
        if mid in ("860", "861", "862"):
            side = {"860": "Home", "861": "Draw", "862": "Away"}[mid]
            return _yes(desc, _x12(*ft) == side or (ft[0] > 0 and ft[1] > 0))
        if mid in ("863", "864", "865"):
            side = {"863": "Home", "864": "Draw", "865": "Away"}[mid]
            return _yes(desc, _x12(*ft) == side or min(ft) == 0)
        if mid == "900041":
            return _yes(desc, ft[0] != ft[1] and min(ft) > 0)
        if mid == "1179":
            if "p1" not in s:
                return None
            d = desc.strip().capitalize()
            if d not in ("Home", "Draw", "Away"):
                return None
            return "W" if d in (_x12(*s["p1"]), _x12(*ft)) else "L"
        # ---- goal-order markets need the timeline goal list
        g = s.get("goals")
        if mid in FIRST_GOAL or mid in ("9", "184", "100", "101", "60180") or mid.startswith("600") or mid.startswith("603"):
            if g is None:
                return None
            if mid in FIRST_GOAL:
                scope = FIRST_GOAL[mid]
                gg = g if scope == "ft" else _half_goals(g, s, scope)
                if gg is None:
                    return None
                first = gg[0][2] if gg else "none"
                d = desc.strip().lower()
                return "W" if d == first else "L" if d in ("home", "away", "none") else None
            if mid == "9":
                last = g[-1][2] if g else "none"
                d = desc.strip().lower()
                return "W" if d == last else "L" if d in ("home", "away", "none") else None
            if mid == "184":
                d = desc.strip().lower()
                if d == "no goal":
                    return "W" if not g else "L"
                mm = re.match(r"(home|away) goal & (home|draw|away)", d)
                if not mm:
                    return None
                return "W" if g and g[0][2] == mm.group(1) and _x12(*ft).lower() == mm.group(2) else "L"
            if mid in ("60010", "60011", "60012", "60020", "60021", "60022"):
                k = 2 if mid.startswith("6001") else 3
                who = {"0": "any", "1": "home", "2": "away"}[mid[-1]]
                return _yes(desc, _streak(g, who, k))
            if mid.startswith("6030") and len(mid) == 5:
                i = int(mid[-1])
                who = ["any", "any", "any", "home", "home", "home", "away", "away", "away"][i]
                k = i % 3 + 1
                return _yes(desc, _lead(g, who, k))
            return None  # first-goal minute bands, early goals: minute rules not verified yet
        # ---- team stats
        if mid in STAT_OU:
            name, scope, who = STAT_OU[mid]
            return _ou(desc, _team_val((st.get(name) or {}).get(scope), who), _spec(spec, "total"))
        if mid in STAT_1X2:
            name, scope = STAT_1X2[mid]
            sc = (st.get(name) or {}).get(scope)
            return sc and _1x2(desc, *sc)
        if mid in STAT_RANGE:
            name, scope, who = STAT_RANGE[mid]
            return _range(desc, _team_val((st.get(name) or {}).get(scope), who))
        if mid in STAT_AH:
            name, scope = STAT_AH[mid]
            sc = (st.get(name) or {}).get(scope)
            mm = re.match(r"\s*(Home|Away)\s*\(?([-+]?[\d.]+)", desc, re.I)
            if not sc or not mm:
                return None
            return _ah(f"{mm.group(1)} ({mm.group(2)})", *sc)
        if mid in STAT_OE:
            name, scope = STAT_OE[mid]
            v = _team_val((st.get(name) or {}).get(scope), "both")
            d = desc.strip().lower()
            if v is None or d not in ("odd", "even"):
                return None
            return "W" if (d == "odd") == (v % 2 == 1) else "L"
        if mid in ("163", "164", "174", "175"):
            seq = s.get("corner_seq")
            if seq is None:
                return None
            seq = sorted(seq)
            if mid in ("174", "175"):
                p1 = (st.get("corners") or {}).get("p1")
                if not p1:
                    return None
                seq = seq[:sum(p1)]
            pick = (seq[0] if mid in ("163", "174") else seq[-1])[1] if seq else "none"
            d = desc.strip().lower()
            return "W" if d == pick else "L" if d in ("home", "away", "none") else None
    except (TypeError, ValueError, KeyError, IndexError):
        return None
    return None


def _half_goals(g, s, scope):
    """goals of one half: the first sum(p1) goals in time order are the first half's"""
    if "p1" not in s:
        return None
    n1 = sum(s["p1"])
    return g[:n1] if scope == "p1" else g[n1:]


def ret(res, odds):
    odds = float(odds)
    return {"W": odds, "L": 0.0, "V": 1.0, "HW": (odds + 1) / 2, "HL": 0.5}.get(res)


def win_value(res):
    """win credit for hit-rate tables: W=1, L=0, half results 0.5; void -> None (left out)"""
    return {"W": 1.0, "L": 0.0, "HW": 0.5, "HL": 0.0}.get(res)


# ================================================================ basketball
def basketball_state(info=None, timeline=None, stats=None):
    """quarters q1..q4 (or two halves for NCAA), ot, regular and incl-OT totals. Markets that need a missing part
    (no period scores, NCAA quarters) settle as unknown; incl-OT markets need only the final result."""
    m = (info or {}).get("match") or {}
    per = m.get("periods") or {}
    res = m.get("result") or {}
    stt = (m.get("status") or {}).get("shortName")
    if res.get("home") is None or not (stt in ("END", "AET", "AOT", "AP") or ((m.get("status") or {}).get("_id") or 0) >= 100):
        return None
    inc = (res["home"], res["away"])
    s = {"inc": inc, "q": None, "reg": None, "p1": None, "p2": None, "had_ot": None}
    pp = [per.get(f"p{i}") for i in range(1, 5)]
    if all(x and x.get("home") is not None for x in pp):
        q = [(x["home"], x["away"]) for x in pp]
        s["q"] = q
        s["p1"] = (q[0][0] + q[1][0], q[0][1] + q[1][1])
        s["p2"] = (q[2][0] + q[3][0], q[2][1] + q[3][1])
    elif pp[0] and pp[1] and pp[0].get("home") is not None and pp[1].get("home") is not None and not pp[2]:
        s["p1"] = (pp[0]["home"], pp[0]["away"])  # two-half format (NCAA men)
        s["p2"] = (pp[1]["home"], pp[1]["away"])
    if s["p1"] and s["p2"]:
        reg = (s["p1"][0] + s["p2"][0], s["p1"][1] + s["p2"][1])
        if reg[0] > inc[0] or reg[1] > inc[1]:
            return None  # inconsistent
        s["reg"] = reg
        s["had_ot"] = reg != inc
        s["ot"] = (inc[0] - reg[0], inc[1] - reg[1])
    elif stt == "END":
        s["reg"], s["had_ot"] = inc, False  # ended without overtime: regular = final
    return s


def _qn(spec, default=1):
    v = _spec(spec, "quarternr")
    return int(v) if v else default


def _named(desc, home, away):
    """replace team names at the start of a label with Home/Away"""
    for nm, lab in ((home, "Home"), (away, "Away")):
        if nm and desc.startswith(nm):
            return lab + desc[len(nm):]
    return desc


B_TOTAL = {"225": ("inc", "both"), "227": ("inc", "home"), "228": ("inc", "away"), "18": ("reg", "both"),
           "68": ("p1", "both"), "69": ("p1", "home"), "70": ("p1", "away")}
B_UNVERIFIED = {"297", "298", "234", "90", "88", "83", "86", "94"}  # 2nd-half markets: OT inclusion not verified


def settle_basketball(mid, spec, desc, s, home=None, away=None):
    mid = str(mid)
    if s is None or desc is None or mid in B_UNVERIFIED:
        return None
    desc = _named(desc.strip(), home, away)
    try:
        if mid in B_TOTAL:
            sc, who = B_TOTAL[mid]
            return _ou(desc, _team_val(s[sc], who), _spec(spec, "total"))
        if mid in ("236", "756", "757"):
            who = {"236": "both", "756": "home", "757": "away"}[mid]
            return _ou(desc, _team_val(s["q"][_qn(spec) - 1], who), _spec(spec, "total"))
        if mid == "223":
            return _ah(desc, *s["inc"])
        if mid == "66":
            return _ah(desc, *s["p1"])
        if mid == "303":
            return _ah(desc, *s["q"][_qn(spec) - 1])
        if mid == "219":
            return _1x2(desc, *s["inc"])
        if mid in ("1", "60"):
            return _1x2(desc, *(s["reg"] if mid == "1" else s["p1"]))
        if mid == "235":
            return _1x2(desc, *s["q"][_qn(spec) - 1])
        if mid in ("11", "64", "302"):
            sc = s["reg"] if mid == "11" else s["p1"] if mid == "64" else s["q"][_qn(spec) - 1]
            return "V" if sc[0] == sc[1] else _1x2(desc, *sc)
        if mid == "14":
            return _eh(desc, spec, *s["reg"])
        if mid == "47":
            st = {"p1": s["p1"], "ft": s["reg"]}
            return _htft(desc, st, home, away)
        if mid in ("229", "74", "304"):
            sc = s["inc"] if mid == "229" else s["p1"] if mid == "74" else s["q"][_qn(spec) - 1]
            d = desc.lower()
            return "W" if (d == "odd") == ((sc[0] + sc[1]) % 2 == 1) else "L" if d in ("odd", "even") else None
        if mid in ("292", "37", "1175", "1177"):
            sc = {"292": s["inc"], "37": s["reg"], "1175": s["q"][0], "1177": s["p1"]}[mid]
            parts = desc.split(" & ")
            if len(parts) != 2:
                return None
            a, b = _1x2(parts[0], *sc), _ou(parts[1].capitalize(), sc[0] + sc[1], _spec(spec, "total"))
            return None if a is None or b not in ("W", "L") else "W" if a == "W" and b == "W" else "L"
        if mid in ("1174", "1176", "1178"):
            sc = {"1174": s["inc"], "1176": s["q"][0], "1178": s["p1"]}[mid]
            parts = desc.split(" & ")
            if len(parts) != 2:
                return None
            a, b = _ah(parts[0], *sc), _ou(parts[1].capitalize(), sc[0] + sc[1], _spec(spec, "total"))
            return None if a not in ("W", "L") or b not in ("W", "L") else "W" if a == "W" and b == "W" else "L"
        if mid == "301":
            sc = s["q"][_qn(spec) - 1]
            mm = re.match(r"(Home|Away) by (\d+)\+", desc)
            mg = sc[0] - sc[1]
            if desc.lower() == "other":
                return "W" if abs(mg) < 3 else "L"  # 3+ is the only band listed on SportyBet
            if not mm:
                return None
            k = int(mm.group(2))
            return "W" if (mg >= k if mm.group(1) == "Home" else -mg >= k) else "L"
        if mid == "220":
            return _yes(desc, s["had_ot"])
        if mid in ("1201", "1203"):
            parts = [s["p1"], s["p2"]] if mid == "1201" else s["q"]
            w = "Home" if all(p[0] > p[1] for p in parts) else "Away" if all(p[1] > p[0] for p in parts) else "None"
            return "W" if desc == w else "L" if desc in ("Home", "Away", "None") else None
        if mid in ("48", "49", "1197", "1199", "1313", "1314"):
            parts = [s["p1"], s["p2"]] if mid in ("48", "49", "1197") else s["q"]
            hw, aw = all(p[0] > p[1] for p in parts), all(p[1] > p[0] for p in parts)
            cond = {"48": hw, "49": aw, "1197": hw or aw, "1199": hw or aw, "1313": hw, "1314": aw}[mid]
            return _yes(desc, cond)
        if mid in ("1193", "1195"):
            tots = [a + b for a, b in s["q"]]
            return _ou(desc, max(tots) if mid == "1193" else min(tots), _spec(spec, "total"))
    except (TypeError, ValueError, KeyError, IndexError):
        return None
    return None


def state_for(sport, info, timeline, stats):
    if sport == "football":
        return football_state(info, timeline, stats)
    if sport == "basketball":
        return basketball_state(info, timeline, stats)
    return None


def settle_any(sport, mid, spec, desc, s, home=None, away=None):
    if sport == "football":
        return settle(mid, spec, desc, s, home, away)
    if sport == "basketball":
        return settle_basketball(mid, spec, desc, s, home, away)
    return None
