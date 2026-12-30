"""Dashboard API. Every business route goes through current_business."""
import logging
from datetime import datetime, timezone
from typing import Annotated, Literal

from bson import ObjectId
from fastapi import APIRouter, BackgroundTasks, Cookie, Depends, HTTPException, Query, Response
from pydantic import AfterValidator, BaseModel, Field, StringConstraints
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from . import account_links, auth
from .automation import normalize
from .config import get_settings
from .db import get_db
from .mailer import MailError

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api")

Db = Annotated[Database, Depends(get_db)]
User = Annotated[dict, Depends(auth.current_user)]
VerifiedUser = Annotated[dict, Depends(auth.verified_user)]
Business = Annotated[dict, Depends(auth.current_business)]

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_lower=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    ),
]
NewPassword = Annotated[str, StringConstraints(min_length=10, max_length=128)]
Token = Annotated[str, StringConstraints(min_length=1, max_length=100)]
Trigger = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
# 4096 is WhatsApp's limit for a text message.
Reply = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4096)]
Fallback = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=4096), AfterValidator(lambda v: v or None)
]


class LoginIn(BaseModel):
    email: Email
    password: str = Field(max_length=128)


class SignupIn(BaseModel):
    name: Name
    email: Email
    password: NewPassword


class ForgotIn(BaseModel):
    email: Email


class ResetIn(BaseModel):
    token: Token
    password: NewPassword


class VerifyIn(BaseModel):
    token: Token


class BusinessIn(BaseModel):
    business_name: Name


class BusinessUpdate(BaseModel):
    business_name: Name
    fallback_message: Fallback


class RuleIn(BaseModel):
    phone_number_id: str
    trigger_type: Literal["exact_match", "contains"]
    trigger_value: Trigger
    response_message: Reply
    is_active: bool = True


def now() -> datetime:
    return datetime.now(timezone.utc)


def pick(doc: dict, *fields: str) -> dict:
    """Return only named fields, so new private fields are never exposed by accident."""
    return {"id": str(doc["_id"]), **{f: doc.get(f) for f in fields}}


def show_business(doc: dict) -> dict:
    return pick(doc, "business_name", "status", "fallback_message")


def show_rule(doc: dict) -> dict:
    return pick(
        doc, "phone_number_id", "trigger_type", "trigger_value", "response_message", "is_active"
    )


# --- Accounts ---


@router.post("/auth/signup", status_code=201)
def signup(data: SignupIn, response: Response, background: BackgroundTasks, db: Db):
    if not get_settings().signups_open:
        raise HTTPException(403, "New accounts are closed. Ask your administrator.")
    user = {
        "name": data.name,
        "email": data.email,
        "email_verified": False,
        "password_hash": auth.hash_password(data.password),
        "created_at": now(),
    }
    try:
        db.users.insert_one(user)
    except DuplicateKeyError:
        raise HTTPException(409, "An account with this email already exists")
    auth.start_session(db, response, user["_id"])
    if get_settings().email_enabled:
        background.add_task(account_links.send_link_quietly, db, user, "verify")
    return {"id": str(user["_id"])}


@router.post("/auth/login")
def login(data: LoginIn, response: Response, db: Db):
    auth.check_throttle(data.email)
    user = db.users.find_one({"email": data.email})
    if not auth.verify_password(data.password, user and user["password_hash"]):
        auth.record_failure(data.email)
        raise HTTPException(401, "Email or password is incorrect")
    auth.clear_failures(data.email)
    auth.start_session(db, response, user["_id"])
    return {"id": str(user["_id"])}


@router.post("/auth/logout", status_code=204)
def logout(response: Response, db: Db, session: str | None = Cookie(None)):
    auth.end_session(db, response, session)


def require_email_enabled() -> None:
    if not get_settings().email_enabled:
        raise HTTPException(503, "Email is not set up yet. Ask your administrator.")


@router.post("/auth/forgot-password", status_code=202)
def forgot_password(data: ForgotIn, background: BackgroundTasks, db: Db):
    require_email_enabled()
    # In the background, so the response is the same whether or not the account exists.
    background.add_task(account_links.send_reset_if_known, db, data.email)
    return {"status": "accepted"}


@router.post("/auth/reset-password", status_code=204)
def reset_password(data: ResetIn, db: Db):
    user_id = account_links.use_link(db, data.token, "reset")
    user = db.users.find_one_and_update(
        {"_id": user_id},
        # The link arrived by email, so it also proves the address.
        {"$set": {"password_hash": auth.hash_password(data.password), "email_verified": True}},
    )
    # Signs out everyone, including whoever may have known the old password.
    db.sessions.delete_many({"user_id": user_id})
    db.account_links.delete_many({"user_id": user_id})
    if user:
        auth.clear_failures(user["email"])


@router.post("/auth/verify-email", status_code=204)
def verify_email(data: VerifyIn, db: Db):
    user_id = account_links.use_link(db, data.token, "verify")
    db.users.update_one({"_id": user_id}, {"$set": {"email_verified": True}})


@router.post("/auth/resend-verification", status_code=204)
def resend_verification(user: User, db: Db):
    require_email_enabled()
    if user.get("email_verified"):
        return
    try:
        account_links.send_link(db, user, "verify")
    except account_links.TooManyLinks:
        raise HTTPException(429, "Too many emails sent. Try again in an hour.")
    except MailError as exc:
        log.error("verify email failed for user %s: %s", user["_id"], exc)
        raise HTTPException(502, "The email could not be sent. Try again later.")


@router.get("/me")
def me(user: User, db: Db):
    ids = [m["business_id"] for m in db.memberships.find({"user_id": user["_id"]})]
    businesses = db.businesses.find({"_id": {"$in": ids}}).sort("created_at", 1)
    return {
        "name": user["name"],
        "email": user["email"],
        "must_verify_email": auth.must_verify_email(user),
        "businesses": [show_business(b) for b in businesses],
    }


# --- Businesses ---


@router.post("/businesses", status_code=201)
def create_business(data: BusinessIn, user: VerifiedUser, db: Db):
    doc = {
        "business_name": data.business_name,
        "status": "active",
        "fallback_message": None,
        "created_at": now(),
    }
    db.businesses.insert_one(doc)
    db.memberships.insert_one(
        {"user_id": user["_id"], "business_id": doc["_id"], "role": "owner", "created_at": now()}
    )
    return show_business(doc)


@router.put("/businesses/{business_id}")
def update_business(data: BusinessUpdate, business: Business, db: Db):
    db.businesses.update_one({"_id": business["_id"]}, {"$set": data.model_dump()})
    return show_business({**business, **data.model_dump()})


@router.get("/businesses/{business_id}/whatsapp-accounts")
def list_accounts(business: Business, db: Db):
    accounts = db.whatsapp_accounts.find({"business_id": business["_id"]}).sort("created_at", 1)
    return [
        pick(a, "phone_number_id", "display_phone_number", "connection_status") for a in accounts
    ]


# --- Rules ---


def check_rule(db: Database, business: dict, data: RuleIn, rule_id: ObjectId | None = None) -> None:
    owned = {"business_id": business["_id"], "phone_number_id": data.phone_number_id}
    if not db.whatsapp_accounts.find_one(owned):
        raise HTTPException(422, "That WhatsApp number is not connected to this business")
    for rule in db.automation_rules.find({**owned, "trigger_type": data.trigger_type}):
        if rule["_id"] != rule_id and normalize(rule["trigger_value"]) == normalize(
            data.trigger_value
        ):
            raise HTTPException(409, "A rule with this trigger already exists")


def rule_key(business: dict, rule_id: str) -> dict:
    if not ObjectId.is_valid(rule_id):
        raise HTTPException(404, "Rule not found")
    return {"_id": ObjectId(rule_id), "business_id": business["_id"]}


@router.get("/businesses/{business_id}/rules")
def list_rules(business: Business, db: Db):
    rules = db.automation_rules.find({"business_id": business["_id"]}).sort("created_at", 1)
    return [show_rule(r) for r in rules]


@router.post("/businesses/{business_id}/rules", status_code=201)
def create_rule(data: RuleIn, business: Business, db: Db):
    check_rule(db, business, data)
    doc = {
        "business_id": business["_id"],
        **data.model_dump(),
        "response_type": "text",
        "created_at": now(),
    }
    db.automation_rules.insert_one(doc)
    return show_rule(doc)


@router.put("/businesses/{business_id}/rules/{rule_id}")
def update_rule(rule_id: str, data: RuleIn, business: Business, db: Db):
    key = rule_key(business, rule_id)
    check_rule(db, business, data, key["_id"])
    if not db.automation_rules.update_one(key, {"$set": data.model_dump()}).matched_count:
        raise HTTPException(404, "Rule not found")
    return {"id": rule_id, **data.model_dump()}


@router.delete("/businesses/{business_id}/rules/{rule_id}", status_code=204)
def delete_rule(rule_id: str, business: Business, db: Db):
    if not db.automation_rules.delete_one(rule_key(business, rule_id)).deleted_count:
        raise HTTPException(404, "Rule not found")


# --- Messages ---


@router.get("/businesses/{business_id}/messages")
def list_messages(business: Business, db: Db, limit: Annotated[int, Query(ge=1, le=500)] = 50):
    found = list(
        db.message_logs.find({"business_id": business["_id"]})
        .sort("created_at", -1)
        .limit(limit + 1)
    )
    fields = ("customer_wa_id", "direction", "message_type", "message_text", "status", "error")
    return {
        "messages": [
            {**pick(m, *fields), "created_at": m["created_at"]} for m in found[:limit]
        ],
        "has_more": len(found) > limit,
    }
