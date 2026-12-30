"""Simulated Meta webhooks against a real MongoDB; only the outgoing HTTP call is faked."""
import hashlib
import hmac
import json

import httpx
import pytest

from app.db import get_db
from app.jobs import run_next

URL = "/webhooks/whatsapp"


def deliver(client, value, number="number-a", secret="test-secret"):
    """Send a signed webhook, like Meta does. Nothing is processed yet."""
    value = {"metadata": {"phone_number_id": number}, **value}
    body = json.dumps({"entry": [{"changes": [{"field": "messages", "value": value}]}]}).encode()
    signature = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return client.post(URL, content=body, headers={"X-Hub-Signature-256": f"sha256={signature}"})


def post(client, *args, **kwargs):
    """Deliver a webhook and run every job that is due."""
    response = deliver(client, *args, **kwargs)
    while run_next(get_db()):
        pass
    return response


def text(body, id="in-1"):
    return {"messages": [{"from": "15550001", "id": id, "type": "text", "text": {"body": body}}]}


def test_verification(client):
    params = {"hub.mode": "subscribe", "hub.verify_token": "test-verify", "hub.challenge": "123"}
    response = client.get(URL, params=params)
    assert (response.status_code, response.text) == (200, "123")
    assert client.get(URL, params={**params, "hub.verify_token": "wrong"}).status_code == 403


def test_bad_or_missing_signature_is_rejected(client, db, sent):
    assert post(client, text("hi"), secret="wrong").status_code == 403
    assert client.post(URL, content=b"{}").status_code == 403
    assert sent == [] and db.message_logs.count_documents({}) == 0


def test_reply_is_sent_and_logged(client, db, sent):
    assert post(client, text("  HI ")).status_code == 200
    assert len(sent) == 1
    assert sent[0]["url"].endswith("/v1.0/number-a/messages")
    assert sent[0]["to"] == "15550001"
    assert "AS Cooling Point" in sent[0]["body"]
    assert db.message_logs.count_documents({"direction": "inbound"}) == 1
    assert db.message_logs.find_one({"direction": "outbound"})["status"] == "accepted"


def test_tenants_are_separate(client, db, sent):
    post(client, text("hi"), number="demo-tenant-b")
    assert [s["body"] for s in sent] == ["Hello from Demo Tenant B."]
    tenant_b = db.businesses.find_one({"business_name": "Demo Tenant B"})["_id"]
    assert db.message_logs.distinct("business_id") == [tenant_b]


def test_unknown_number_is_ignored(client, db, sent):
    assert post(client, text("hi"), number="unknown").status_code == 200
    assert sent == [] and db.message_logs.count_documents({}) == 0


def test_redelivery_replies_once(client, sent):
    post(client, text("hi"))
    post(client, text("hi"))
    assert len(sent) == 1


@pytest.mark.parametrize(
    "body, replies", [("What is the PRICE?", 1), ("priceless", 0), ("this", 0)]
)
def test_matching(client, sent, body, replies):
    post(client, text(body))
    assert len(sent) == replies


def test_inactive_rule_and_fallback(client, db, sent):
    db.automation_rules.update_many({}, {"$set": {"is_active": False}})
    post(client, text("hi"))
    assert sent == []
    db.businesses.update_many({}, {"$set": {"fallback_message": "We will reply soon."}})
    post(client, text("hi", id="in-2"))
    assert [s["body"] for s in sent] == ["We will reply soon."]


def test_non_text_is_logged_without_reply(client, db, sent):
    post(client, {"messages": [{"from": "15550001", "id": "in-1", "type": "image", "image": {}}]})
    assert sent == [] and db.message_logs.find_one()["message_type"] == "image"


def test_status_only_moves_forward(client, db):
    post(client, text("hi"))
    for status in ("read", "delivered"):
        post(client, {"statuses": [{"id": "out-1", "status": status}]})
    assert db.message_logs.find_one({"meta_message_id": "out-1"})["status"] == "read"


def test_send_failure_is_logged(client, db, monkeypatch):
    error = {"error": {"code": 190, "message": "Token expired"}}
    monkeypatch.setattr("app.whatsapp.httpx.post", lambda *a, **k: httpx.Response(401, json=error))
    assert post(client, text("hi")).status_code == 200
    log = db.message_logs.find_one({"direction": "outbound"})
    assert log["status"] == "failed" and "190" in log["error"]
