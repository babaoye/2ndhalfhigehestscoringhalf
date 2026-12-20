"""Baseball history from MLB's free official Stats API (statsapi.mlb.com). No login, no key.

Saves, per season, every finished game with its inning-by-inning line score (runs, hits, errors per inning):
  MLB (sportId 1: regular season + postseason)                          2015 -> now
  Winter Leagues (sportId 17: Venezuela LVBP, Dominican LIDOM, Mexico
  LMP, Puerto Rico, Arizona Fall League ...: the leagues SportyBet lists
  from October to February)                                             2015 -> now

Where things go (tracking/baseball/):
  raw/{mlb|winter}_{season}.json   the API answers exactly as downloaded
  games.csv                        one row per finished game: date, league, teams, final score, innings, runs per inning
                                   (rebuilt from raw/ on every run)
The current season is always re-downloaded; finished seasons are skipped once on disk.
Japan (NPB) and Korea (KBO) are not in this API.

Usage (from oddsportal_bt/):  python collect_baseball.py [--from 2015]
"""
from __future__ import annotations

import argparse
import csv
import json
import time
from datetime import date
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "tracking" / "baseball"
RAW = OUT / "raw"
API = "https://statsapi.mlb.com/api/v1/schedule"
SPORTS = {"mlb": 1, "winter": 17}
UA = {"User-Agent": "Mozilla/5.0 (free-data research collector)"}


def season_now(kind: str) -> int:
    t = date.today()
    # A winter-league season is named by the year it starts (Oct-Feb); MLB by its calendar year.
    return t.year if (kind == "mlb" or t.month >= 9) else t.year - 1


def download(kind: str, season: int) -> str:
    path = RAW / f"{kind}_{season}.json"
    if path.exists() and season < season_now(kind):
        return f"skip  {path.name}"
    params = {"sportId": SPORTS[kind], "season": season, "hydrate": "linescore,team(league)"}
    if kind == "mlb":
        params["gameType"] = "R,F,D,L,W"   # regular season + all postseason rounds
    for attempt in range(1, 4):
        try:
            r = requests.get(API, params=params, headers=UA, timeout=120)
            r.raise_for_status()
            RAW.mkdir(parents=True, exist_ok=True)
            path.write_bytes(r.content)
            n = r.json().get("totalGames")
            time.sleep(1)
            return f"saved {path.name}: {n} games ({len(r.content) / 1e6:.1f} MB)"
        except Exception as exc:
            if attempt == 3:
                return f"FAIL  {path.name}: {exc}"
            time.sleep(10 * attempt)
    return ""


def build_csv() -> int:
    rows = []
    for path in sorted(RAW.glob("*.json")):
        kind = path.stem.split("_")[0]
        data = json.loads(path.read_text(encoding="utf-8"))
        for d in data.get("dates", []):
            for g in d.get("games", []):
                if g.get("status", {}).get("abstractGameState") != "Final":
                    continue
                ls = g.get("linescore") or {}
                inns = ls.get("innings") or []
                h, a = g["teams"]["home"], g["teams"]["away"]
                if h.get("score") is None or a.get("score") is None:
                    continue
                league = (h["team"].get("league") or {}).get("name", "")
                rows.append({
                    "game_pk": g["gamePk"], "kind": kind, "season": g.get("season"), "game_type": g.get("gameType"),
                    "date": g.get("officialDate"), "league": league,
                    "home": h["team"].get("name"), "away": a["team"].get("name"),
                    "home_runs": h["score"], "away_runs": a["score"],
                    "home_hits": (ls.get("teams") or {}).get("home", {}).get("hits"),
                    "away_hits": (ls.get("teams") or {}).get("away", {}).get("hits"),
                    "innings": len(inns), "scheduled_innings": ls.get("scheduledInnings"),
                    "home_by_inning": " ".join(str(i.get("home", {}).get("runs", "")) for i in inns),
                    "away_by_inning": " ".join(str(i.get("away", {}).get("runs", "")) for i in inns),
                })
    with open(OUT / "games.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    return len(rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="MLB + winter league inning scores (free MLB Stats API)")
    ap.add_argument("--from", dest="start", type=int, default=2015)
    a = ap.parse_args()
    for kind in SPORTS:
        for season in range(a.start, season_now(kind) + 1):
            print(download(kind, season), flush=True)
    print(f"games.csv: {build_csv()} finished games -> {OUT / 'games.csv'}", flush=True)
