"""Single-use emailed links that confirm an address or reset a password."""
import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Literal

from bson import ObjectId
from fastapi import HTTPException
from pymongo.database import Database

from .auth import hash_token
from .config import get_settings
from .mailer import MailError, send_email

log = logging.getLogger(__name__)

Purpose = Literal["verify", "reset"]
MAX_PER_HOUR = 3
LIFETIME = {"verify": timedelta(hours=24), "reset": timedelta(hours=1)}
EMAILS = {
    "verify": (
        "Confirm your email address",
        "Hello {name},\n\n"
        "Confirm your email address to start using your dashboard:\n\n{link}\n\n"
        "The link works once and expires in 24 hours.\n\n"
        "If you did not create this account, do not open the link. Ignore this email.\n",
    ),
    "reset": (
        "Reset your password",
        "Hello {name},\n\n"
        "Choose a new password for your dashboard account:\n\n{link}\n\n"
        "The link works once and expires in 1 hour.\n\n"
        "If you did not ask for this, ignore this email. Your password has not changed.\n",
    ),
}


class TooManyLinks(Exception):
    pass


def send_link(db: Database, user: dict, purpose: Purpose) -> None:
    now = datetime.now(timezone.utc)
    recent = {
        "user_id": user["_id"],
        "purpose": purpose,
        "created_at": {"$gt": now - timedelta(hours=1)},
    }
    if db.account_links.count_documents(recent) >= MAX_PER_HOUR:
        raise TooManyLinks
    token = secrets.token_urlsafe(32)
    # Only the hash is stored, so a database leak does not expose working links.
    link_id = db.account_links.insert_one(
        {
            "token_hash": hash_token(token),
            "user_id": user["_id"],
            "purpose": purpose,
            "created_at": now,
            "expires_at": now + LIFETIME[purpose],
        }
    ).inserted_id
    # After "#", so the token never reaches a server log or a Referer header.
    link = f"{get_settings().app_url.rstrip('/')}/#{purpose}={token}"
    subject, text = EMAILS[purpose]
    try:
        send_email(user["email"], subject, text.format(name=user["name"], link=link))
    except MailError:
        # An email that never left should not count towards the hourly limit.
        db.account_links.delete_one({"_id": link_id})
        raise


def send_link_quietly(db: Database, user: dict, purpose: Purpose) -> None:
    """For background use, where there is no response left to report a problem in."""
    try:
        send_link(db, user, purpose)
    except TooManyLinks:
        log.warning("%s email skipped: hourly limit reached for user %s", purpose, user["_id"])
    except MailError as exc:
        log.error("%s email failed for user %s: %s", purpose, user["_id"], exc)


def send_reset_if_known(db: Database, email: str) -> None:
    if user := db.users.find_one({"email": email}):
        send_link_quietly(db, user, "reset")


def use_link(db: Database, token: str, purpose: Purpose) -> ObjectId:
    """Return the link's user. Deleting it in the same step means it works only once."""
    link = db.account_links.find_one_and_delete(
        {
            "token_hash": hash_token(token),
            "purpose": purpose,
            "expires_at": {"$gt": datetime.now(timezone.utc)},
        }
    )
    if not link:
        raise HTTPException(400, "This link has expired or was already used. Request a new one.")
    return link["user_id"]
