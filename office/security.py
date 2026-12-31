"""The Security agent's checks: fixed rules in code, run on every new project before it goes live.

These are basic checks, not a full security audit.
"""
import os
import re

SECRET_NAMES = ("GROQ_API_KEY", "OPENROUTER_API_KEY", "GITHUB_TOKEN", "VERCEL_TOKEN", "TAVILY_API_KEY",
                "BREVO_API_KEY", "OFFICE_SECRET", "OFFICE_PASSWORD")
KEY = re.compile(r"(gsk_|sk-or-|tvly-|xkeysib-|vcp_|ghp_|github_pat_)[A-Za-z0-9_\-]{12,}")

def hide_secrets(files):
    """No key or password of the office may leave with a project. Returns the files that had one."""
    secrets = [value for value in (os.getenv(n) for n in SECRET_NAMES) if value and len(value) >= 8]
    found = []
    for name, text in files.items():
        clean = KEY.sub("removed", text)
        for value in secrets:
            clean = clean.replace(value, "removed")
        if clean != text:
            files[name] = clean
            found.append(f"{name}: removed a key or password")
    return found
