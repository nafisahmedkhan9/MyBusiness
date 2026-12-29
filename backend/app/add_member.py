"""Give a dashboard user access to the business that owns the number in .env.

    python -m app.add_member you@example.com

A command, not a web page, so nobody can claim a business by signing up.
"""
import sys
from datetime import datetime, timezone

from pymongo.database import Database

from .config import get_settings
from .db import ensure_indexes, get_db


def add_member(db: Database, email: str, phone_number_id: str) -> str:
    ensure_indexes(db)
    user = db.users.find_one({"email": email.strip().lower()})
    if not user:
        raise SystemExit("No user with that email. Sign up in the dashboard first.")
    account = db.whatsapp_accounts.find_one({"phone_number_id": phone_number_id})
    if not account:
        raise SystemExit("That number is not set up. Run: python -m app.seed")
    db.memberships.update_one(
        {"user_id": user["_id"], "business_id": account["business_id"]},
        {"$setOnInsert": {"role": "owner", "created_at": datetime.now(timezone.utc)}},
        upsert=True,
    )
    return db.businesses.find_one({"_id": account["business_id"]})["business_name"]


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python -m app.add_member you@example.com")
    name = add_member(get_db(), sys.argv[1], get_settings().whatsapp_phone_number_id)
    print(f"Access granted to {name}. Refresh the dashboard.")
