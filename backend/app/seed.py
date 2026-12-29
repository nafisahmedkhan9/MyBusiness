"""Create two test tenants: python -m app.seed

Safe to run again: numbers that already exist are left alone, so changes made in
the dashboard are kept. A new number in .env is added to the existing business.
"""
from datetime import datetime, timezone

from pymongo.database import Database

from .config import get_settings
from .db import ensure_indexes, get_db


def seed(db: Database, phone_number_id: str) -> None:
    ensure_indexes(db)
    tenants = [
        (
            "AS Cooling Point",
            phone_number_id,
            "Hello! Welcome to AS Cooling Point. How can we help you today?",
        ),
        # Fake number, used only to prove tenant separation.
        ("Demo Tenant B", "demo-tenant-b", "Hello from Demo Tenant B."),
    ]
    for name, number_id, welcome in tenants:
        if db.whatsapp_accounts.find_one({"phone_number_id": number_id}):
            continue
        now = datetime.now(timezone.utc)
        # Only businesses with a number, so a signup with the same name is never matched.
        connected = db.whatsapp_accounts.distinct("business_id")
        business = db.businesses.find_one({"_id": {"$in": connected}, "business_name": name})
        business_id = (
            business["_id"]
            if business
            else db.businesses.insert_one(
                {
                    "business_name": name,
                    "status": "active",
                    "fallback_message": None,
                    "created_at": now,
                }
            ).inserted_id
        )
        db.whatsapp_accounts.insert_one(
            {
                "business_id": business_id,
                "phone_number_id": number_id,
                "connection_status": "connected",
                "onboarding_mode": "cloud_api",
                "created_at": now,
            }
        )
        db.automation_rules.insert_many(
            {
                "business_id": business_id,
                "phone_number_id": number_id,
                "trigger_type": trigger_type,
                "trigger_value": trigger,
                "response_type": "text",
                "response_message": reply,
                "is_active": True,
                "created_at": now,
            }
            for trigger_type, trigger, reply in [
                ("exact_match", "hi", welcome),
                (
                    "contains",
                    "price",
                    f"Thanks for asking! {name} will send you price details shortly.",
                ),
            ]
        )


if __name__ == "__main__":
    seed(get_db(), get_settings().whatsapp_phone_number_id)
    print("Test tenants are ready.")
