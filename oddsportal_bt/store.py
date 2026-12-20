"""SQLite storage for collected OddsPortal matches and odds."""
import json, sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "op_backtest.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS matches (
  eid TEXT PRIMARY KEY, sport TEXT, country TEXT, league TEXT, league_url TEXT, season TEXT,
  ts INTEGER, home TEXT, away TEXT, ft_h INTEGER, ft_a INTEGER, partial TEXT,
  odds_done INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_m_sport_ts ON matches(sport, ts);
CREATE TABLE IF NOT EXISTS odds (
  eid TEXT, bt INTEGER, scope INTEGER, line REAL, close TEXT, open TEXT, n_books INTEGER,
  PRIMARY KEY (eid, bt, scope, line)
);
CREATE TABLE IF NOT EXISTS fetched (eid TEXT, bt INTEGER, scope INTEGER, PRIMARY KEY (eid, bt, scope));
CREATE TABLE IF NOT EXISTS bookies (id TEXT PRIMARY KEY, name TEXT);
"""


def connect(path=DB_PATH):
    con = sqlite3.connect(path, timeout=60)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con


def upsert_match(con, m):
    con.execute(
        """INSERT INTO matches(eid,sport,country,league,league_url,season,ts,home,away,ft_h,ft_a,partial)
           VALUES(:eid,:sport,:country,:league,:league_url,:season,:ts,:home,:away,:ft_h,:ft_a,:partial)
           ON CONFLICT(eid) DO UPDATE SET ft_h=excluded.ft_h, ft_a=excluded.ft_a, partial=excluded.partial,
             ts=excluded.ts, league=excluded.league, season=COALESCE(excluded.season, matches.season)""",
        m,
    )


def save_market(con, eid, bt, scope, lines):
    """lines: {line: {"close": {bk: [..]}, "open": {bk: [..]}}}; line=0 for line-less markets.
    Merges with what is already stored: OddsPortal serves a different bookmaker set depending on where the
    visitor appears to be, so a later download may add books (or lack ones an earlier download had)."""
    for line, d in lines.items():
        old = con.execute("SELECT close, open FROM odds WHERE eid=? AND bt=? AND scope=? AND line=?",
                          (eid, bt, scope, float(line))).fetchone()
        close, opn = dict(d["close"]), dict(d["open"])
        if old:
            close = {**json.loads(old["close"] or "{}"), **close}
            opn = {**json.loads(old["open"] or "{}"), **opn}
        con.execute(
            "INSERT OR REPLACE INTO odds(eid,bt,scope,line,close,open,n_books) VALUES(?,?,?,?,?,?,?)",
            (eid, bt, scope, float(line), json.dumps(close), json.dumps(opn), len(close)),
        )
    con.execute("INSERT OR REPLACE INTO fetched(eid,bt,scope) VALUES(?,?,?)", (eid, bt, scope))
