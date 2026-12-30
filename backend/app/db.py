from functools import lru_cache

from pymongo import ASCENDING, MongoClient
from pymongo.database import Database

from .config import get_settings


@lru_cache
def get_db() -> Database:
    settings = get_settings()
    client = MongoClient(settings.mongodb_uri, serverSelectionTimeoutMS=5000, tz_aware=True)
    return client[settings.mongodb_db]


def ensure_indexes(db: Database) -> None:
    db.whatsapp_accounts.create_index("phone_number_id", unique=True)
    db.automation_rules.create_index([("business_id", ASCENDING), ("phone_number_id", ASCENDING)])
    db.message_logs.create_index([("business_id", ASCENDING), ("created_at", ASCENDING)])
    # Makes redelivered webhooks harmless. Partial, because failed sends have no ID.
    db.message_logs.create_index(
        "meta_message_id",
        unique=True,
        partialFilterExpression={"meta_message_id": {"$type": "string"}},
    )
    db.users.create_index("email", unique=True)
    db.memberships.create_index([("user_id", ASCENDING), ("business_id", ASCENDING)], unique=True)
    db.sessions.create_index("token_hash", unique=True)
    db.sessions.create_index("expires_at", expireAfterSeconds=0)
    db.account_links.create_index("token_hash", unique=True)
    db.account_links.create_index("user_id")
    db.account_links.create_index("expires_at", expireAfterSeconds=0)
