"""The Security agent's checks: fixed rules in code, run on every new project before it goes live.

These are basic checks, not a full security audit.
"""
import os
import re

SECRET_NAMES = ("GROQ_API_KEY", "OPENROUTER_API_KEY", "GITHUB_TOKEN", "VERCEL_TOKEN", "TAVILY_API_KEY",
                "BREVO_API_KEY", "OFFICE_SECRET", "OFFICE_PASSWORD")
KEY = re.compile(r"(gsk_|sk-or-|tvly-|xkeysib-|vcp_|ghp_|github_pat_)[A-Za-z0-9_\-]{12,}")

# what a page written by a model must not contain: (pattern, replacement, what it is)
UNSAFE = [(re.compile(pattern, re.I | re.S), new, what) for pattern, new, what in (
    (r"<script\b.*?(</script>|$)", "", "a script"),
    (r"<(iframe|object|embed)\b[^>]*>(.*?</\1>)?", "", "an embedded outside page"),
    (r"<input\b[^>]*(type=[\"']?password|(name|id)=[\"']?(card|cvv|cvc))[^>]*>", "", "a password or card field"),
    (r"(<[a-z][^>]*?)\son[a-z]+\s*=\s*(\"[^\"]*\"|'[^']*')", r"\1", "a hidden click action"),
    (r"(href|src|action)\s*=\s*([\"'])\s*(https?:|//|javascript:)[^\"']*\2", r'\1="#"', "an outside link"),
)]


def clean_pages(files):
    """Remove unsafe parts from the pages the models wrote. Returns what was removed."""
    found = []
    for name in [n for n in files if n.endswith(".html")]:
        for pattern, new, what in UNSAFE:
            total = 0
            while True:  # a tag can carry several of the same thing
                files[name], count = pattern.subn(new, files[name])
                total += count
                if not count or new == r'\1="#"':
                    break
            if total:
                found.append(f"{name}: removed {what}")
    return found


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
