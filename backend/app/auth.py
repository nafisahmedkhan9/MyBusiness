import hashlib
import hmac
import secrets
import time
from datetime import datetime, timedelta, timezone

from bson import ObjectId
from fastapi import Cookie, Depends, HTTPException, Response
from pymongo.database import Database

from .config import get_settings
from .db import get_db

COOKIE = "session"
SESSION_DAYS = 7
MAX_FAILURES = 5
FAILURE_WINDOW_SECONDS = 15 * 60

# In memory, so it resets on restart and is per process. Use Redis when hosting.
_failures: dict[str, list[float]] = {}


def _scrypt(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=5, maxmem=64 * 1024 * 1024)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"{salt.hex()}:{_scrypt(password, salt).hex()}"


# Checked when the email is unknown, so both cases take the same time.
_DUMMY_HASH = hash_password(secrets.token_hex(16))


def verify_password(password: str, stored: str | None) -> bool:
    salt, digest = (stored or _DUMMY_HASH).split(":")
    matches = hmac.compare_digest(_scrypt(password, bytes.fromhex(salt)).hex(), digest)
    return matches and stored is not None


def check_throttle(email: str) -> None:
    cutoff = time.monotonic() - FAILURE_WINDOW_SECONDS
    for key in list(_failures):
        recent = [t for t in _failures.get(key, []) if t > cutoff]
        if recent:
            _failures[key] = recent
        else:
            _failures.pop(key, None)
    if len(_failures.get(email, [])) >= MAX_FAILURES:
        raise HTTPException(429, "Too many failed attempts. Try again in 15 minutes.")


def record_failure(email: str) -> None:
    _failures.setdefault(email, []).append(time.monotonic())


def clear_failures(email: str) -> None:
    _failures.pop(email, None)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def start_session(db: Database, response: Response, user_id: ObjectId) -> None:
    token = secrets.token_urlsafe(32)
    # Only the hash is stored, so a database leak does not expose live sessions.
    db.sessions.insert_one(
        {
            "token_hash": hash_token(token),
            "user_id": user_id,
            "expires_at": datetime.now(timezone.utc) + timedelta(days=SESSION_DAYS),
        }
    )
    response.set_cookie(
        COOKIE,
        token,
        max_age=SESSION_DAYS * 86400,
        httponly=True,
        secure=True,  # Browsers also accept this on http://localhost.
        samesite="strict",
    )


def end_session(db: Database, response: Response, token: str | None) -> None:
    if token:
        db.sessions.delete_one({"token_hash": hash_token(token)})
    response.delete_cookie(COOKIE, httponly=True, secure=True, samesite="strict")


def current_user(
    session: str | None = Cookie(None), db: Database = Depends(get_db)
) -> dict:
    record = session and db.sessions.find_one(
        {"token_hash": hash_token(session), "expires_at": {"$gt": datetime.now(timezone.utc)}}
    )
    user = record and db.users.find_one({"_id": record["user_id"]})
    if not user:
        raise HTTPException(401, "Please log in")
    return user


def must_verify_email(user: dict) -> bool:
    """Not required while email is off, because no confirmation link could be sent."""
    return get_settings().email_enabled and not user.get("email_verified")


def verified_user(user: dict = Depends(current_user)) -> dict:
    if must_verify_email(user):
        raise HTTPException(403, "Confirm your email address first")
    return user


def current_business(
    business_id: str, user: dict = Depends(verified_user), db: Database = Depends(get_db)
) -> dict:
    """The only way routes get a business: it must be one the user belongs to."""
    if ObjectId.is_valid(business_id):
        key = ObjectId(business_id)
        if db.memberships.find_one({"user_id": user["_id"], "business_id": key}):
            if business := db.businesses.find_one({"_id": key}):
                return business
    # The same answer for "missing" and "not yours", so IDs cannot be probed.
    raise HTTPException(404, "Business not found")
