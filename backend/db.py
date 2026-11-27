"""SQLite incident store. WAL mode, one shared connection guarded by a lock."""
import sqlite3
import threading
import time

import config

_lock = threading.Lock()
_conn = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS incidents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    level TEXT NOT NULL,
    event TEXT NOT NULL,
    label TEXT,
    confidence REAL,
    track_id INTEGER,
    source TEXT,
    snapshot TEXT,
    details TEXT,
    idem_key TEXT UNIQUE,
    notify_status TEXT DEFAULT 'not_sent'
);
CREATE INDEX IF NOT EXISTS idx_incidents_ts ON incidents(ts DESC);
"""


def _db():
    global _conn
    if _conn is None:
        config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        _conn = sqlite3.connect(str(config.DB_PATH), check_same_thread=False)
        _conn.row_factory = sqlite3.Row
        _conn.execute("PRAGMA journal_mode=WAL")
        _conn.execute("PRAGMA synchronous=NORMAL")
        _conn.executescript(SCHEMA)
        _conn.commit()
    return _conn


def add_incident(inc: dict):
    """Insert an incident. Returns its id, or None if idem_key already exists (retry)."""
    with _lock:
        cur = _db().execute(
            """INSERT OR IGNORE INTO incidents
               (ts, level, event, label, confidence, track_id, source, snapshot, details, idem_key, notify_status)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (inc["ts"], inc["level"], inc["event"], inc.get("label"), inc.get("confidence"),
             inc.get("track_id"), inc.get("source"), inc.get("snapshot"), inc.get("details"),
             inc["idem_key"], inc.get("notify_status", "not_sent")),
        )
        _db().commit()
        return cur.lastrowid if cur.rowcount else None


def set_notify_status(incident_id: int, status: str):
    with _lock:
        _db().execute("UPDATE incidents SET notify_status=? WHERE id=?", (status, incident_id))
        _db().commit()


def list_incidents(limit: int = 50):
    with _lock:
        rows = _db().execute("SELECT * FROM incidents ORDER BY ts DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def summary():
    start_of_day = time.mktime(time.localtime()[:3] + (0, 0, 0, 0, 0, -1))
    with _lock:
        total = _db().execute("SELECT COUNT(*) c FROM incidents").fetchone()["c"]
        today = _db().execute("SELECT COUNT(*) c FROM incidents WHERE ts >= ?", (start_of_day,)).fetchone()["c"]
        critical = _db().execute("SELECT COUNT(*) c FROM incidents WHERE level='critical' AND ts >= ?", (start_of_day,)).fetchone()["c"]
    return {"total": total, "today": today, "critical_today": critical}


def ok() -> bool:
    try:
        with _lock:
            _db().execute("SELECT 1")
        return True
    except Exception:
        return False
