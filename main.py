"""Start the app:  python main.py   (keys come from the .env file or the environment)"""
import os
from pathlib import Path


def load_env(path=Path(__file__).parent / ".env"):
    """Read NAME=value lines. Empty values are skipped, and variables already set win."""
    if path.exists():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            name, sep, value = line.strip().partition("=")
            if sep and not name.startswith("#") and value.strip():
                os.environ.setdefault(name.strip(), value.strip().strip("\"'"))


load_env()  # before the office is imported: its settings are read at import time

from office.server import serve  # noqa: E402

if __name__ == "__main__":
    serve()
