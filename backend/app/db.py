from functools import lru_cache

from pymongo import ASCENDING, MongoClient
from pymongo.database import Database

from .config import get_settings


# Promised in frontend/privacy.html. Change both together.
MESSAGE_DAYS = 30


@lru_cache
def get_db() -> Database:
    settings = get_settings()
    client = MongoClient(settings.mongodb_uri, serverSelectionTimeoutMS=5000, tz_aware=True)
    return client[settings.mongodb_db]


def ensure_indexes(db: Database) -> None:
    db.whatsapp_accounts.create_index("phone_number_id", unique=True)
    db.automation_rules.create_index([("business_id", ASCENDING), ("phone_number_id", ASCENDING)])
    db.message_logs.create_index([("business_id", ASCENDING), ("created_at", ASCENDING)])
    # MongoDB deletes messages by itself once they reach this age.
    db.message_logs.create_index("created_at", expireAfterSeconds=MESSAGE_DAYS * 86400)
    # Makes redelivered webhooks harmless. Partial, because failed sends have no ID.
    db.message_logs.create_index(
        "meta_message_id",
        unique=True,
        partialFilterExpression={"meta_message_id": {"$type": "string"}},
    )
    # One reply per customer message, however often its job runs.
    db.message_logs.create_index(
        "reply_to", unique=True, partialFilterExpression={"reply_to": {"$type": "string"}}
    )
    db.webhook_jobs.create_index([("status", ASCENDING), ("run_at", ASCENDING)])
    db.webhook_jobs.create_index("expires_at", expireAfterSeconds=0)
    db.users.create_index("email", unique=True)
    db.memberships.create_index([("user_id", ASCENDING), ("business_id", ASCENDING)], unique=True)
    db.sessions.create_index("token_hash", unique=True)
    db.sessions.create_index("expires_at", expireAfterSeconds=0)
    db.account_links.create_index("token_hash", unique=True)
    db.account_links.create_index("user_id")
    db.account_links.create_index("expires_at", expireAfterSeconds=0)
