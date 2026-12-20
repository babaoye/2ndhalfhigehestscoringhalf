"""B6 Cricket collector (Cricsheet.org free ball-by-ball JSON ZIPs -> tracking/cricket/cricket.db).

Unlocks DATA_GAPS.md B6 markets:
  team innings total, total fours and sixes, extras, run outs, top batter/bowler, player runs.

Usage:
  python oddsportal_bt/collect_cricket.py
"""
from __future__ import annotations

import io
import json
import sqlite3
import zipfile
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "tracking" / "cricket"
ZIP_DIR = OUT_DIR / "zips"
DB_PATH = OUT_DIR / "cricket.db"

CRICSHEET_ZIPS = {
    "ipl": "https://cricsheet.org/downloads/ipl_json.zip",
    "bbl": "https://cricsheet.org/downloads/bbl_json.zip",
    "t20i": "https://cricsheet.org/downloads/t20s_json.zip",
    "odi": "https://cricsheet.org/downloads/odis_json.zip",
    "psl": "https://cricsheet.org/downloads/psl_json.zip",
    "cpl": "https://cricsheet.org/downloads/cpl_json.zip",
    "bpl": "https://cricsheet.org/downloads/bpl_json.zip",
    "hundred": "https://cricsheet.org/downloads/hnd_json.zip",
}


def init_db() -> sqlite3.Connection:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ZIP_DIR.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS matches (
            match_id TEXT PRIMARY KEY,
            comp TEXT,
            match_type TEXT,
            season TEXT,
            date TEXT,
            venue TEXT,
            team1 TEXT,
            team2 TEXT,
            winner TEXT,
            gender TEXT
        );
        CREATE TABLE IF NOT EXISTS innings (
            match_id TEXT,
            inning_no INTEGER,
            batting_team TEXT,
            runs INTEGER,
            wickets INTEGER,
            fours INTEGER,
            sixes INTEGER,
            extras INTEGER,
            run_outs INTEGER,
            balls INTEGER,
            PRIMARY KEY (match_id, inning_no)
        );
        CREATE TABLE IF NOT EXISTS batters (
            match_id TEXT,
            inning_no INTEGER,
            team TEXT,
            player TEXT,
            runs INTEGER,
            balls INTEGER,
            fours INTEGER,
            sixes INTEGER,
            PRIMARY KEY (match_id, inning_no, player)
        );
        CREATE INDEX IF NOT EXISTS idx_cr_comp_date ON matches(comp, date);
        """
    )
    return con


def ingest_zip(con: sqlite3.Connection, comp: str, zip_path: Path) -> int:
    added = 0
    with zipfile.ZipFile(zip_path) as zf:
        names = [n for n in zf.namelist() if n.endswith(".json")]
        existing = {r[0] for r in con.execute("SELECT match_id FROM matches WHERE comp=?", (comp,))}
        for name in names:
            mid = f"{comp}_{Path(name).stem}"
            if mid in existing:
                continue
            d = json.loads(zf.read(name))
            info = d.get("info") or {}
            teams = info.get("teams") or ["", ""]
            dates = info.get("dates") or [""]
            winner = (info.get("outcome") or {}).get("winner") or ""
            con.execute(
                "INSERT OR REPLACE INTO matches VALUES (?,?,?,?,?,?,?,?,?,?)",
                (
                    mid,
                    comp,
                    info.get("match_type", ""),
                    str(info.get("season", "")),
                    str(dates[0]),
                    info.get("venue", ""),
                    teams[0] if len(teams) > 0 else "",
                    teams[1] if len(teams) > 1 else "",
                    winner,
                    info.get("gender", ""),
                ),
            )
            for idx, inn in enumerate(d.get("innings") or [], start=1):
                team = inn.get("team", "")
                runs = wickets = fours = sixes = extras = run_outs = balls = 0
                bat_stats: dict[str, list[int]] = {}
                for ov in inn.get("overs") or []:
                    for dlv in ov.get("deliveries") or []:
                        r_obj = dlv.get("runs") or {}
                        b_runs = int(r_obj.get("batter") or 0)
                        e_runs = int(r_obj.get("extras") or 0)
                        t_runs = int(r_obj.get("total") or 0)
                        runs += t_runs
                        extras += e_runs
                        is_wide = "wides" in (dlv.get("extras") or {})
                        if not is_wide:
                            balls += 1
                        if b_runs == 4:
                            fours += 1
                        elif b_runs == 6:
                            sixes += 1
                        batter = dlv.get("batter") or ""
                        if batter:
                            st = bat_stats.setdefault(batter, [0, 0, 0, 0])
                            st[0] += b_runs
                            if not is_wide:
                                st[1] += 1
                            if b_runs == 4:
                                st[2] += 1
                            elif b_runs == 6:
                                st[3] += 1
                        for w in dlv.get("wickets") or []:
                            wickets += 1
                            if (w.get("kind") or "").lower() == "run out":
                                run_outs += 1
                con.execute(
                    "INSERT OR REPLACE INTO innings VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (mid, idx, team, runs, wickets, fours, sixes, extras, run_outs, balls),
                )
                for player, (pr, pb, p4, p6) in bat_stats.items():
                    con.execute(
                        "INSERT OR REPLACE INTO batters VALUES (?,?,?,?,?,?,?,?)",
                        (mid, idx, team, player, pr, pb, p4, p6),
                    )
            added += 1
    con.commit()
    return added


def main() -> None:
    con = init_db()
    sess = requests.Session()
    sess.headers.update({"User-Agent": "Mozilla/5.0"})
    total = 0
    for comp, url in CRICSHEET_ZIPS.items():
        zp = ZIP_DIR / f"{comp}_json.zip"
        if not zp.exists():
            print(f"Downloading {comp} from {url} ...", flush=True)
            r = sess.get(url, timeout=60)
            if r.status_code != 200:
                print(f"  WARN {comp}: HTTP {r.status_code}", flush=True)
                continue
            zp.write_bytes(r.content)
        n = ingest_zip(con, comp, zp)
        total += n
        print(f"  {comp}: +{n} matches ingested -> {DB_PATH}", flush=True)
    m_cnt = con.execute("SELECT COUNT(*) FROM matches").fetchone()[0]
    i_cnt = con.execute("SELECT COUNT(*) FROM innings").fetchone()[0]
    print(f"DONE cricket: {m_cnt} matches, {i_cnt} innings in {DB_PATH}", flush=True)


if __name__ == "__main__":
    main()
