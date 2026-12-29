"""Keep the full detail of every error in data/errors.log (on Vercel: /tmp), for debugging."""
import os
import traceback
from datetime import datetime
from pathlib import Path

PATH = Path("/tmp/errors.log") if os.getenv("VERCEL") else Path(__file__).parent.parent / "data" / "errors.log"


def record(where, error):
    detail = "".join(traceback.format_exception(type(error), error, error.__traceback__))
    print(f"ERROR in {where}: {error}", flush=True)
    try:
        PATH.parent.mkdir(parents=True, exist_ok=True)
        with PATH.open("a", encoding="utf-8") as file:
            file.write(f"--- {datetime.now():%Y-%m-%d %H:%M:%S} {where}\n{detail}\n")
    except OSError:
        pass


def fatal(error):
    """A wrong key or no free requests left: every later step would fail the same way."""
    return getattr(error, "status_code", None) in (401, 403) or "429" in str(error)
