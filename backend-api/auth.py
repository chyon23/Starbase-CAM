"""
auth.py – password hashing + signed session tokens, stdlib only.

Token = base64url(json{uid, usr, role, exp}) + "." + HMAC-SHA256 hex signature.
Stored in an HttpOnly cookie so <img> requests to /snapshots are authenticated too.
"""
import base64
import hashlib
import hmac
import json
import os
import time

from config import AUTH_SECRET

COOKIE_NAME = "sb_session"
TOKEN_TTL_SECONDS = 12 * 3600
ROLES = ("admin", "hr")

_SCRYPT = dict(n=2**14, r=8, p=1)


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, **_SCRYPT)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, salt_hex, digest_hex = stored.split("$")
    except ValueError:
        return False
    if algo != "scrypt":
        return False
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), **_SCRYPT)
    return hmac.compare_digest(digest.hex(), digest_hex)


def _sign(data: str) -> str:
    return hmac.new(AUTH_SECRET.encode(), data.encode(), hashlib.sha256).hexdigest()


def make_token(user_id: int, username: str, role: str) -> str:
    payload = {"uid": user_id, "usr": username, "role": role, "exp": int(time.time()) + TOKEN_TTL_SECONDS}
    data = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode()
    return f"{data}.{_sign(data)}"


def read_token(token: str | None) -> dict | None:
    """Return the payload if the token is authentic and unexpired, else None."""
    if not token or "." not in token:
        return None
    data, sig = token.rsplit(".", 1)
    if not hmac.compare_digest(_sign(data), sig):
        return None
    try:
        payload = json.loads(base64.urlsafe_b64decode(data))
    except ValueError:
        return None
    if payload.get("exp", 0) < time.time() or payload.get("role") not in ROLES:
        return None
    return payload


if __name__ == "__main__":
    # Self-check: python auth.py
    h = hash_password("s3cret!")
    assert verify_password("s3cret!", h) and not verify_password("wrong", h)
    assert not verify_password("x", "garbage")
    t = make_token(1, "alice", "admin")
    assert read_token(t)["usr"] == "alice"
    data, sig = t.rsplit(".", 1)
    forged = base64.urlsafe_b64encode(
        json.dumps({"uid": 1, "usr": "alice", "role": "admin", "exp": 9999999999}).encode()
    ).decode()
    assert read_token(f"{forged}.{sig}") is None
    assert read_token(t[:-1] + ("0" if t[-1] != "0" else "1")) is None
    assert read_token(None) is None and read_token("junk") is None
    print("auth self-check OK")
