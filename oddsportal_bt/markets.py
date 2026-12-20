"""Market catalogue (OddsPortal bettingTypeId / scopeId) and settlement rules.

OddsPortal ids:
  bettingType: 1=1X2  2=Over/Under  3=Home/Away (moneyline)  4=Double chance  5=Asian handicap
               6=Draw no bet  13=Both teams to score
  scope (football):   2=Full time (90')  3=1st half  4=2nd half
  scope (basketball): 1=Full time incl. OT  2=Regulation  3=1st half  4=2nd half  8/9/10/11=Q1..Q4
"""
import math

# key -> (bettingTypeId, scopeId, outcome names, has_line)
MARKETS = {
    "football": {
        "1X2_FT":  (1, 2, ["home", "draw", "away"], False),
        "1X2_1H":  (1, 3, ["home", "draw", "away"], False),
        "DC_FT":   (4, 2, ["1X", "12", "X2"], False),
        "DNB_FT":  (6, 2, ["home", "away"], False),
        "BTTS_FT": (13, 2, ["yes", "no"], False),
        "OU_FT":   (2, 2, ["over", "under"], True),
        "OU_1H":   (2, 3, ["over", "under"], True),
        "OU_2H":   (2, 4, ["over", "under"], True),
        "AH_FT":   (5, 2, ["home", "away"], True),
    },
    "basketball": {
        "ML_OT":   (3, 1, ["home", "away"], False),
        "OU_OT":   (2, 1, ["over", "under"], True),
        "OU_1H":   (2, 3, ["over", "under"], True),
        "OU_2H":   (2, 4, ["over", "under"], True),
        "OU_Q1":   (2, 8, ["over", "under"], True),
        "AH_OT":   (5, 1, ["home", "away"], True),
        "AH_1H":   (5, 3, ["home", "away"], True),
    },
    "hockey": {  # scope 2 = regular time (SportyBet settles totals on it), 1 = incl. OT
        "1X2_FT":  (1, 2, ["home", "draw", "away"], False),
        "OU_FT":   (2, 2, ["over", "under"], True),
        "ML_OT":   (3, 1, ["home", "away"], False),
    },
    "volleyball": {
        "ML_FT":   (3, 1, ["home", "away"], False),
        "OU_FT":   (2, 1, ["over", "under"], True),
        "AH_FT":   (5, 1, ["home", "away"], True),
    },
    "handball": {
        "1X2_FT":  (1, 2, ["home", "draw", "away"], False),
        "OU_FT":   (2, 2, ["over", "under"], True),
        "OU_1H":   (2, 3, ["over", "under"], True),
        "AH_FT":   (5, 2, ["home", "away"], True),
    },
    "rugby-union": {
        "1X2_FT":  (1, 2, ["home", "draw", "away"], False),
        "OU_FT":   (2, 2, ["over", "under"], True),
        "AH_FT":   (5, 2, ["home", "away"], True),
    },
}
SPORT_ID = {"football": 1, "basketball": 3, "hockey": 4, "handball": 7, "rugby-union": 8, "volleyball": 12}
DEFAULT_MARKETS = {
    "football": ["1X2_FT", "DC_FT", "BTTS_FT", "OU_FT", "OU_1H", "OU_2H", "AH_FT"],
    "basketball": ["ML_OT", "OU_OT", "OU_1H", "OU_Q1", "AH_OT", "AH_1H"],
    "hockey": ["1X2_FT", "OU_FT"],
    "volleyball": ["ML_FT", "OU_FT"],
    "handball": ["1X2_FT", "OU_FT", "OU_1H"],
    "rugby-union": ["1X2_FT", "OU_FT"],
}


def parse_score(s):
    """'2:1' -> (2, 1); returns None if not parseable."""
    try:
        h, a = str(s).split(":")
        return int(h), int(a)
    except Exception:
        return None


def periods(partial):
    """'0:0, 1:1' -> [(0,0),(1,1)]"""
    if not partial:
        return []
    out = []
    for p in str(partial).split(","):
        sc = parse_score(p.strip())
        if sc is None:
            return []
        out.append(sc)
    return out


def scope_score(sport, match, scope):
    """(home, away) points/goals for the scope, or None if unknown."""
    per = periods(match["partial"])
    ft = (match["ft_h"], match["ft_a"]) if match["ft_h"] is not None else None
    if sport == "football":
        if scope == 2:
            if len(per) >= 2:  # 90' score; excludes extra time in cup ties
                return per[0][0] + per[1][0], per[0][1] + per[1][1]
            return ft
        if scope == 3:
            return per[0] if len(per) >= 1 else None
        if scope == 4:
            return per[1] if len(per) >= 2 else None
    elif sport == "hockey":
        if scope == 1:
            return ft
        if scope == 2:  # regular time = 3 periods
            return (sum(p[0] for p in per[:3]), sum(p[1] for p in per[:3])) if len(per) >= 3 else None
    else:
        if scope == 1:
            return ft
        if scope == 2:
            return (sum(p[0] for p in per[:4]), sum(p[1] for p in per[:4])) if len(per) >= 4 else None
        if scope == 3:
            return (per[0][0] + per[1][0], per[0][1] + per[1][1]) if len(per) >= 2 else None
        if scope == 4:
            return (per[2][0] + per[3][0], per[2][1] + per[3][1]) if len(per) >= 4 else None
        if scope in (8, 9, 10, 11):
            i = scope - 8
            return per[i] if len(per) > i else None
    return None


def _split_line(line):
    """Asian quarter lines split stake in two: 2.25 -> [2.0, 2.5]."""
    q = round(line * 4) % 2
    if q == 1:  # .25 / .75
        return [line - 0.25, line + 0.25]
    return [line]


def _grade_single(diff):
    """diff>0 win, diff<0 loss, 0 push -> result multiplier part (1 win, 0 push(0.5 marker), -1 loss)."""
    return 1 if diff > 1e-9 else (-1 if diff < -1e-9 else 0)


def settle(sport, market, outcome, line, score, odds):
    """Profit for 1 unit staked at decimal `odds`. Returns (profit, result) where result in
    'W','L','P','HW','HL'. score = (home, away) for the market's scope."""
    h, a = score
    kind = market.split("_")[0]
    if kind in ("1X2",):
        win = {"home": h > a, "draw": h == a, "away": h < a}[outcome]
        return (odds - 1, "W") if win else (-1.0, "L")
    if kind == "DC":
        win = {"1X": h >= a, "12": h != a, "X2": h <= a}[outcome]
        return (odds - 1, "W") if win else (-1.0, "L")
    if kind in ("DNB", "ML"):
        if h == a:
            return (0.0, "P") if kind == "DNB" else (-1.0, "L")
        win = (h > a) if outcome == "home" else (a > h)
        return (odds - 1, "W") if win else (-1.0, "L")
    if kind == "BTTS":
        win = (h > 0 and a > 0) == (outcome == "yes")
        return (odds - 1, "W") if win else (-1.0, "L")
    if kind in ("OU", "AH"):
        parts = _split_line(line)
        tot = 0.0
        grades = []
        for ln in parts:
            if kind == "OU":
                d = (h + a) - ln
                g = _grade_single(d if outcome == "over" else -d)
            else:  # line is the HOME handicap
                d = (h + ln) - a
                g = _grade_single(d if outcome == "home" else -d)
            grades.append(g)
            tot += (odds - 1) if g == 1 else (-1.0 if g == -1 else 0.0)
        profit = tot / len(parts)
        s = sum(grades)
        if len(parts) == 1:
            res = {1: "W", -1: "L", 0: "P"}[s]
        else:
            res = {2: "W", -2: "L", 1: "HW", -1: "HL", 0: "P"}[s]
        return profit, res
    raise ValueError(market)


def fair_probs(odds_list, total=1.0):
    """Multiplicative de-vig: [o1,o2,..] -> fair probs summing to `total`
    (1 for normal markets; 2 for double chance, where each option covers two of the three results)."""
    inv = [1.0 / o for o in odds_list]
    s = sum(inv)
    return [total * x / s for x in inv]


def fair_total(market):
    return 2.0 if market.startswith("DC") else 1.0
