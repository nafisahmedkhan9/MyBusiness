"""Delete a person's data on request. Shows what it would delete, unless given --yes.

    python -m app.erase customer 919800000000
    python -m app.erase account you@example.com --yes
"""
import re
import sys

from pymongo.database import Database

from .config import get_settings
from .db import get_db


def customer_data(db: Database, number: str) -> list[tuple[str, dict]]:
    """Everything held about someone who wrote to a business."""
    wa_id = re.sub(r"\D", "", number)
    if len(wa_id) < 7:
        raise SystemExit("Give the full number with its country code, for example 919800000000.")
    return [
        ("webhook_jobs", {"$or": [{"event.from": wa_id}, {"event.recipient_id": wa_id}]}),
        ("message_logs", {"customer_wa_id": wa_id}),
    ]


def account_data(db: Database, email: str) -> list[tuple[str, dict]]:
    """A dashboard user, and every business that nobody else has access to."""
    user = db.users.find_one({"email": email.strip().lower()})
    if not user:
        raise SystemExit("No user with that email.")
    businesses = [
        b
        for b in db.memberships.distinct("business_id", {"user_id": user["_id"]})
        if not db.memberships.find_one({"business_id": b, "user_id": {"$ne": user["_id"]}})
    ]
    owned = {"business_id": {"$in": businesses}}
    numbers = db.whatsapp_accounts.distinct("phone_number_id", owned)
    # The user goes last, so an interrupted run can simply be started again.
    return [
        ("webhook_jobs", {"phone_number_id": {"$in": numbers}}),
        ("message_logs", owned),
        ("automation_rules", owned),
        ("whatsapp_accounts", owned),
        ("businesses", {"_id": {"$in": businesses}}),
        ("sessions", {"user_id": user["_id"]}),
        ("account_links", {"user_id": user["_id"]}),
        ("memberships", {"user_id": user["_id"]}),
        ("users", {"_id": user["_id"]}),
    ]


def main(db: Database, args: list[str]) -> None:
    confirmed = "--yes" in args
    args = [a for a in args if a != "--yes"]
    finders = {"customer": customer_data, "account": account_data}
    if len(args) != 2 or args[0] not in finders:
        raise SystemExit(__doc__)
    for collection, query in finders[args[0]](db, args[1]):
        if confirmed:
            print(f"{collection}: deleted {db[collection].delete_many(query).deleted_count}")
        else:
            print(f"{collection}: {db[collection].count_documents(query)}")
    if not confirmed:
        print("Nothing was deleted. Add --yes to delete these for good.")


if __name__ == "__main__":
    settings = get_settings()
    # Only the part after any username and password.
    host = settings.mongodb_uri.split("//")[-1].split("@")[-1].split("/")[0]
    print(f"Database: {settings.mongodb_db} on {host}")
    main(get_db(), sys.argv[1:])
