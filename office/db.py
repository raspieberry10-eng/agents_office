"""SQLite storage: runs, tasks, messages, approvals and the activity log."""
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock

# Vercel can only write to /tmp, and clears it from time to time: history there is temporary.
PATH = os.getenv("OFFICE_DB") or ("/tmp/office.db" if os.getenv("VERCEL")
                                  else str(Path(__file__).parent.parent / "data" / "office.db"))
_lock = Lock()  # departments write from parallel threads
SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (id INTEGER PRIMARY KEY, created TEXT, goal TEXT, status TEXT, report TEXT);
CREATE TABLE IF NOT EXISTS tasks (run_id INTEGER, agent TEXT, status TEXT, result TEXT, note TEXT, updated TEXT,
                                  PRIMARY KEY (run_id, agent));
CREATE TABLE IF NOT EXISTS messages (run_id INTEGER, sender TEXT, receiver TEXT, question TEXT, reply TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS approvals (run_id INTEGER, tool TEXT, status TEXT, result TEXT, decided TEXT,
                                      PRIMARY KEY (run_id, tool));
CREATE TABLE IF NOT EXISTS audit (created TEXT, run_id INTEGER, actor TEXT, action TEXT, detail TEXT);
"""


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def query(sql, *args):
    """Run one statement. Returns the rows as dicts, or the new row's id for an INSERT."""
    with _lock:
        Path(PATH).parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(PATH)
        con.row_factory = sqlite3.Row
        try:
            con.executescript(SCHEMA)
            with con:
                cur = con.execute(sql, args)
                rows = [dict(r) for r in cur.fetchall()]
            return cur.lastrowid if sql.lstrip().upper().startswith("INSERT") else rows
        finally:
            con.close()


def log(run_id, actor, action, detail=""):
    query("INSERT INTO audit VALUES (?,?,?,?,?)", now(), run_id, actor, action, str(detail)[:300])


def set_task(run_id, agent, status, result=None, note=None):
    query("INSERT INTO tasks VALUES (?,?,?,?,?,?) ON CONFLICT(run_id, agent) DO UPDATE SET status=excluded.status, "
          "result=COALESCE(excluded.result, result), note=COALESCE(excluded.note, note), updated=excluded.updated",
          run_id, agent, status, result, note, now())
    log(run_id, agent, "task " + status, note or "")


def clear_history():
    """Delete the past runs and the activity log. Websites and their orders are kept."""
    for table in ("runs", "tasks", "messages", "approvals", "audit"):
        query(f"DELETE FROM {table}")


def history():
    return {"runs": query("SELECT r.id, r.created, r.goal, r.status, r.report, "
                          "(SELECT COUNT(*) FROM tasks t WHERE t.run_id=r.id AND t.status='COMPLETED') AS done, "
                          "(SELECT COUNT(*) FROM tasks t WHERE t.run_id=r.id) AS total "
                          "FROM runs r ORDER BY r.id DESC LIMIT 20"),
            "activity": query("SELECT * FROM audit ORDER BY rowid DESC LIMIT 60")}
