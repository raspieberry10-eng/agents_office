"""Lasting copy of the history in Convex. SQLite stays the working store; this is used only when configured.

Settings come from CONVEX_URL and OFFICE_SECRET (on a laptop, cloud/.env.local is read too).
"""
import json
import os
import urllib.request
from pathlib import Path

from . import db


def _settings():
    values = {}
    local = Path(__file__).parent.parent / "cloud" / ".env.local"
    if local.exists():
        for line in local.read_text(encoding="utf-8").splitlines():
            name, sep, value = line.partition("=")
            if sep and not name.startswith("#"):
                values[name.strip()] = value.split("#")[0].strip()
    return (os.getenv("CONVEX_URL") or values.get("CONVEX_URL"),
            os.getenv("OFFICE_SECRET") or values.get("OFFICE_SECRET"))


def _call(kind, path, args):
    url, secret = _settings()
    body = json.dumps({"path": path, "args": {"secret": secret, **args}, "format": "json"}).encode()
    request = urllib.request.Request(f"{url}/api/{kind}", body, {"Content-Type": "application/json"})
    reply = json.load(urllib.request.urlopen(request, timeout=15))
    if reply.get("status") != "success":
        raise RuntimeError(reply.get("errorMessage", "Convex call failed"))
    return reply["value"]


def enabled():
    return all(_settings())


def save(run_id, actor=None):
    """Copy one run and its activity (only `actor`'s latest entry, if given). Never stops the office."""
    if not enabled():
        return
    try:
        found = db.query("SELECT created, goal, status, report, "
                         "(SELECT COUNT(*) FROM tasks WHERE run_id=runs.id AND status='COMPLETED') AS done, "
                         "(SELECT COUNT(*) FROM tasks WHERE run_id=runs.id) AS total FROM runs WHERE id=?", run_id)
        if not found:
            return
        run = {**found[0], "key": f"{found[0]['created']}#{run_id}", "report": found[0]["report"] or ""}
        sql = "SELECT created, actor, action, detail FROM audit WHERE run_id=? AND action NOT LIKE 'task %'"
        if actor:
            activity = db.query(sql + " AND actor=? ORDER BY rowid DESC LIMIT 1", run_id, actor)
        else:
            activity = db.query(sql + " ORDER BY rowid", run_id)
        _call("mutation", "history:save", {"run": run, "activity": activity})
    except Exception as e:
        print(f"history not copied to Convex: {e}", flush=True)


def save_screen(at, goal, data):
    """Keep the full page of a run. False when there is no database or it refused: the browser still has its copy."""
    if not enabled():
        return False
    try:
        _call("mutation", "screens:save", {"at": at, "goal": goal[:300], "data": data})
        return True
    except Exception as e:
        print(f"page not saved in Convex: {e}", flush=True)
        return False


def screens(at=None):
    """The saved pages (when and what goal), or one page by its time."""
    if not enabled():
        return None if at else []
    try:
        if at:
            return _call("query", "screens:get", {"at": at})
        return _call("query", "screens:list", {})
    except Exception as e:
        print(f"saved pages not read from Convex: {e}", flush=True)
        return None if at else []


def clear_history():
    """Delete the history in both places. A Convex error is raised, so the Owner is not told it worked."""
    if enabled():
        _call("mutation", "history:clear", {})
    db.clear_history()


def history():
    """The history from Convex, or from SQLite when Convex is not set up or cannot be reached."""
    if enabled():
        try:
            found = _call("query", "history:list", {})
            for run in found["runs"]:
                run["id"] = run["key"].rsplit("#", 1)[-1]
                run["done"], run["total"] = int(run["done"]), int(run["total"])
            return found
        except Exception as e:
            print(f"history not read from Convex: {e}", flush=True)
    return db.history()
