"""Email to the Owner through Brevo, when BREVO_API_KEY and BREVO_SENDER_EMAIL are set.

Mail goes to the Owner (OWNER_EMAIL, or the sender address). Only the signed-in Owner may name another address
(see server.py), never a visitor of a website.
"""
import json
import os
import urllib.request

from . import errors


def send(subject, text, to=None):
    """Returns True if Brevo accepted it. A mail problem never stops the office."""
    key, sender = os.getenv("BREVO_API_KEY"), os.getenv("BREVO_SENDER_EMAIL")
    if not (key and sender):
        return False
    body = {"sender": {"email": sender, "name": os.getenv("BREVO_SENDER_NAME") or "Agentic Office"},
            "to": [{"email": to or os.getenv("OWNER_EMAIL") or sender}],
            "subject": subject[:150], "textContent": text[:20000]}
    request = urllib.request.Request("https://api.brevo.com/v3/smtp/email", json.dumps(body).encode(),
                                     {"api-key": key, "Content-Type": "application/json", "Accept": "application/json"})
    try:
        urllib.request.urlopen(request, timeout=10).close()
        return True
    except Exception as e:
        errors.record("email", f"{e} {getattr(e, 'read', lambda: b'')()[:200]}")
        return False
