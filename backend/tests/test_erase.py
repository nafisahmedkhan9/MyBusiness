import pytest

from app import erase
from app.add_member import add_member
from app.db import MESSAGE_DAYS
from tests.test_api import signup
from tests.test_webhook import deliver, post, text


def snapshot(db):
    return {name: list(db[name].find()) for name in sorted(db.list_collection_names())}


def test_messages_expire(db):
    index = db.message_logs.index_information()["created_at_1"]
    assert index["expireAfterSeconds"] == MESSAGE_DAYS * 86400 == 30 * 86400


def test_customer_is_erased_everywhere(client, db):
    post(client, text("hi", id="a"))
    post(client, text("hi", id="b"), number="demo-tenant-b")
    deliver(client, text("hi", id="waiting"))
    other = text("hi", id="other")
    other["messages"][0]["from"] = "15550002"
    post(client, other)
    deliver(client, text("hi", id="waiting-2"))
    before = snapshot(db)
    erase.main(db, ["customer", "+1 555-0001"])
    assert snapshot(db) == before  # Only a preview without --yes.
    erase.main(db, ["customer", "+1 555-0001", "--yes"])
    assert "15550001" not in str(snapshot(db))
    assert db.message_logs.count_documents({"customer_wa_id": "15550002"}) == 2


@pytest.mark.parametrize("number", ["", "+", "123", "abc"])
def test_incomplete_number_is_refused(db, number):
    with pytest.raises(SystemExit):
        erase.main(db, ["customer", number, "--yes"])


def test_account_takes_only_its_own_businesses(client, db):
    signup(client, "partner@example.com")
    add_member(db, "partner@example.com", "demo-tenant-b")
    signup(client, "owner@example.com")
    add_member(db, "owner@example.com", "number-a")
    add_member(db, "owner@example.com", "demo-tenant-b")
    post(client, text("hi", id="a"))
    post(client, text("hi", id="b"), number="demo-tenant-b")
    shared = db.businesses.find_one({"business_name": "Demo Tenant B"})["_id"]

    erase.main(db, ["account", "Owner@example.com", "--yes"])
    assert db.users.distinct("email") == ["partner@example.com"]
    assert db.businesses.distinct("_id") == [shared]
    for name in ("message_logs", "automation_rules", "whatsapp_accounts", "memberships"):
        assert db[name].distinct("business_id") == [shared], name
    assert db.webhook_jobs.distinct("phone_number_id") == ["demo-tenant-b"]
    assert db.sessions.count_documents({}) == 1


def test_unknown_account_changes_nothing(client, db):
    before = snapshot(db)
    with pytest.raises(SystemExit):
        erase.main(db, ["account", "nobody@example.com", "--yes"])
    assert snapshot(db) == before
