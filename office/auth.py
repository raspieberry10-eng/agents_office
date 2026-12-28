"""Owner login. It is switched on by setting OFFICE_PASSWORD (user name: OFFICE_USER, default "owner")."""
import hashlib
import hmac
import os
import time

USER = os.getenv("OFFICE_USER", "owner")
PASSWORD = os.getenv("OFFICE_PASSWORD", "")
COOKIE = "office_session"
LASTS = 12 * 60 * 60  # seconds a login stays valid


def enabled():
    return bool(PASSWORD)


def check(user, password):
    ok_user = hmac.compare_digest(str(user).encode(), USER.encode())
    ok_password = hmac.compare_digest(str(password).encode(), PASSWORD.encode())
    return ok_user and ok_password


def _sign(expires):
    return hmac.new(PASSWORD.encode(), f"{USER}:{expires}".encode(), hashlib.sha256).hexdigest()


def new_session():
    """A signed cookie value. Nothing is stored, so it also works on Vercel."""
    expires = str(int(time.time()) + LASTS)
    return f"{expires}.{_sign(expires)}"


def valid(cookie_header):
    if not enabled():
        return True
    for part in (cookie_header or "").split(";"):
        name, _, value = part.strip().partition("=")
        if name == COOKIE:
            expires, _, signature = value.partition(".")
            return (expires.isdigit() and int(expires) > time.time()
                    and hmac.compare_digest(signature, _sign(expires)))
    return False
