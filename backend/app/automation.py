import logging
import re
from datetime import datetime, timezone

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


def process_payload(db: Database, payload: dict) -> None:
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            if change.get("field") != "messages":
                continue
            value = change.get("value", {})
            phone_number_id = value.get("metadata", {}).get("phone_number_id")
            for handler, events in (
                (handle_message, value.get("messages", [])),
                (handle_status, value.get("statuses", [])),
            ):
                for event in events:
                    try:
                        handler(db, phone_number_id, event)
                    except Exception:
                        # One bad event must not drop the others.
                        logger.exception("Failed to process a webhook event")


def handle_message(db: Database, phone_number_id: str, message: dict) -> None:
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
        logger.info("Ignoring a redelivered message")
        return

    if text is None:
        logger.info("Received a %s message; no reply sent", message["type"])
        return

    rules = db.automation_rules.find(
        {"business_id": business["_id"], "phone_number_id": phone_number_id, "is_active": True}
    )
    rule = match_rule(list(rules), text)
    reply = rule["response_message"] if rule else business.get("fallback_message")
    if not reply:
        logger.info("No rule matched and no fallback is set; no reply sent")
        return

    outbound = {
        **log,
        "direction": "outbound",
        "message_type": "text",
        "message_text": reply,
        "rule_id": rule["_id"] if rule else None,
    }
    try:
        outbound["meta_message_id"] = send_text(phone_number_id, message["from"], reply)
        outbound["status"] = "accepted"
        logger.info("Reply sent")
    except SendError as exc:
        outbound["status"] = "failed"
        outbound["error"] = str(exc)
        logger.error("Reply failed: %s", exc)
    db.message_logs.insert_one({**outbound, "created_at": datetime.now(timezone.utc)})


def handle_status(db: Database, phone_number_id: str, status: dict) -> None:
    new_status = status["status"]
    update = {"status": new_status}
    if status.get("errors"):
        update["error"] = str(status["errors"][0].get("code"))
        logger.error("Delivery failed: code=%s", update["error"])
    db.message_logs.update_one(
        {
            "meta_message_id": status["id"],
            "phone_number_id": phone_number_id,
            "direction": "outbound",
            "status": {"$in": EARLIER_STATUSES.get(new_status, [])},
        },
        {"$set": update},
    )
