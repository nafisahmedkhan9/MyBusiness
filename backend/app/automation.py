import logging
import re
from datetime import datetime, timezone

from bson import ObjectId
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from .whatsapp import SendError, send_text

logger = logging.getLogger(__name__)

# Statuses can arrive out of order; only ever move forward.
EARLIER_STATUSES = {
    "sent": ["accepted"],
    "delivered": ["accepted", "sent"],
    "read": ["accepted", "sent", "delivered"],
    "failed": ["accepted", "sent"],
}


def normalize(text: str) -> str:
    return " ".join(text.split()).casefold()


def match_rule(rules: list[dict], text: str) -> dict | None:
    """Exact matches win over contains matches; the oldest rule wins a tie."""
    text = normalize(text)
    rules = sorted(rules, key=lambda r: r["created_at"])
    for rule in rules:
        if rule["trigger_type"] == "exact_match" and normalize(rule["trigger_value"]) == text:
            return rule
    for rule in rules:
        trigger = normalize(rule["trigger_value"])
        # Whole words only, so "hi" does not match "this".
        if (
            rule["trigger_type"] == "contains"
            and trigger
            and re.search(rf"(?<!\w){re.escape(trigger)}(?!\w)", text)
        ):
            return rule
    return None


class Retry(Exception):
    """The job should run again later."""


def handle_message(
    db: Database, phone_number_id: str, message: dict, attempt: int, is_last: bool
) -> None:
    account = db.whatsapp_accounts.find_one({"phone_number_id": phone_number_id})
    business = account and db.businesses.find_one(
        {"_id": account["business_id"], "status": "active"}
    )
    if not business:
        logger.warning("No active business for phone_number_id=%s", phone_number_id)
        return

    text = message.get("text", {}).get("body")
    log = {
        "business_id": business["_id"],
        "phone_number_id": phone_number_id,
        "customer_wa_id": message["from"],
    }
    try:
        db.message_logs.insert_one(
            {
                **log,
                "direction": "inbound",
                "message_type": message["type"],
                "message_text": text,
                "meta_message_id": message["id"],
                "status": "received",
                "created_at": datetime.now(timezone.utc),
            }
        )
    except DuplicateKeyError:
        # Expected when resuming. On a first attempt, it was handled long ago.
        if attempt == 1:
            logger.info("Ignoring a redelivered message")
            return

    if text is None:
        logger.info("Received a %s message; no reply sent", message["type"])
        return

    # The reply is saved before sending, so a retry sends the same one, and only if needed.
    outbound = db.message_logs.find_one({"reply_to": message["id"]})
    if not outbound:
        reply, rule_id = choose_reply(db, business, phone_number_id, text)
        if not reply:
            logger.info("No rule matched and no fallback is set; no reply sent")
            return
        outbound = {
            **log,
            "direction": "outbound",
            "message_type": "text",
            "message_text": reply,
            "rule_id": rule_id,
            "reply_to": message["id"],
            "status": "queued",
            "created_at": datetime.now(timezone.utc),
        }
        db.message_logs.insert_one(outbound)
    if outbound["status"] != "queued":
        return

    try:
        sent_id = send_text(phone_number_id, message["from"], outbound["message_text"])
    except SendError as exc:
        if exc.can_retry and not is_last:
            raise Retry(str(exc)) from exc
        result = {"status": "failed", "error": str(exc)}
        logger.error("Reply failed: %s", exc)
    else:
        result = {"status": "accepted", "meta_message_id": sent_id}
        logger.info("Reply sent")
    db.message_logs.update_one({"_id": outbound["_id"]}, {"$set": result})


def choose_reply(
    db: Database, business: dict, phone_number_id: str, text: str
) -> tuple[str | None, ObjectId | None]:
    rules = db.automation_rules.find(
        {"business_id": business["_id"], "phone_number_id": phone_number_id, "is_active": True}
    )
    if rule := match_rule(list(rules), text):
        return rule["response_message"], rule["_id"]
    return business.get("fallback_message"), None


def handle_status(
    db: Database, phone_number_id: str, status: dict, attempt: int, is_last: bool
) -> None:
    new_status = status["status"]
    key = {
        "meta_message_id": status["id"],
        "phone_number_id": phone_number_id,
        "direction": "outbound",
    }
    update = {"status": new_status}
    if status.get("errors"):
        update["error"] = str(status["errors"][0].get("code"))
        logger.error("Delivery failed: code=%s", update["error"])
    changed = db.message_logs.update_one(
        {**key, "status": {"$in": EARLIER_STATUSES.get(new_status, [])}}, {"$set": update}
    ).matched_count
    # Meta can report a status before the reply's ID is saved. If it is still unknown
    # after a few tries, the message was not sent from here.
    if not changed and attempt < 3 and not db.message_logs.find_one(key):
        raise Retry("the message is not known yet")
