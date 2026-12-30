import pytest
from fastapi.testclient import TestClient

from app.add_member import add_member
from app.config import get_settings
from app.main import app
from app.seed import seed

PASSWORD = "correct horse battery"


def signup(client, email="owner@example.com"):
    client.cookies.clear()
    response = client.post(
        "/api/auth/signup", json={"name": "Owner", "email": email, "password": PASSWORD}
    )
    assert response.status_code == 201
    return response


@pytest.fixture
def base(client, db):
    """Signed in as the owner of the seeded business."""
    signup(client)
    add_member(db, "Owner@example.com", "number-a")
    return f"/api/businesses/{client.get('/api/me').json()['businesses'][0]['id']}"


def rule(**changes):
    return {
        "phone_number_id": "number-a",
        "trigger_type": "exact_match",
        "trigger_value": "Hours",
        "response_message": "We open at 9.",
        "is_active": True,
        **changes,
    }


def test_signup_login_logout(client, db):
    cookie = signup(client).headers["set-cookie"]
    assert all(flag in cookie for flag in ("HttpOnly", "Secure", "SameSite=strict"))
    user = db.users.find_one()
    assert PASSWORD not in str(user)
    assert client.cookies["session"] not in str(db.sessions.find_one())
    assert client.get("/api/me").json() == {
        "name": "Owner", "email": "owner@example.com", "must_verify_email": False,
        "businesses": [],
    }

    old = client.cookies["session"]
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/me", headers={"Cookie": f"session={old}"}).status_code == 401

    login = {"email": "OWNER@example.com", "password": PASSWORD}
    assert client.post("/api/auth/login", json={**login, "password": "nope"}).status_code == 401
    assert client.post("/api/auth/login", json=login).status_code == 200
    assert client.get("/api/me").status_code == 200


def test_duplicate_email_and_short_password(client):
    signup(client)
    body = {"name": "X", "email": "OWNER@example.com", "password": PASSWORD}
    assert client.post("/api/auth/signup", json=body).status_code == 409
    body = {"name": "X", "email": "x@example.com", "password": "short"}
    assert client.post("/api/auth/signup", json=body).status_code == 422


def test_login_is_throttled(client):
    signup(client)
    bad = {"email": "owner@example.com", "password": "wrong"}
    codes = [client.post("/api/auth/login", json=bad).status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]


def test_rule_lifecycle(client, base):
    created = client.post(f"{base}/rules", json=rule())
    assert created.status_code == 201
    url = f"{base}/rules/{created.json()['id']}"
    assert client.post(f"{base}/rules", json=rule(trigger_value=" hours ")).status_code == 409
    assert client.put(url, json=rule(is_active=False)).json()["is_active"] is False
    assert len(client.get(f"{base}/rules").json()) == 3
    assert client.delete(url).status_code == 204
    assert client.delete(url).status_code == 404


@pytest.mark.parametrize(
    "changes",
    [
        {"trigger_value": "  "},
        {"response_message": ""},
        {"response_message": "x" * 4097},
        {"trigger_type": "regex"},
        {"phone_number_id": "demo-tenant-b"},
    ],
)
def test_invalid_rules_are_rejected(client, base, changes):
    assert client.post(f"{base}/rules", json=rule(**changes)).status_code == 422


def test_every_business_route_needs_membership(client, db, base):
    """Covers all routes, including ones added later."""
    rule_id = client.get(f"{base}/rules").json()[0]["id"]
    before = list(db.automation_rules.find()), list(db.businesses.find())
    signup(client, "stranger@example.com")
    stranger = client.cookies["session"]
    checked = 0
    for path, methods in app.openapi()["paths"].items():
        if "{business_id}" not in path:
            continue
        url = path.replace("/api/businesses/{business_id}", base).replace("{rule_id}", rule_id)
        for method in methods:
            body = rule() if "rules" in path else {"business_name": "Mine", "fallback_message": ""}
            json = body if method in ("post", "put") else None
            with TestClient(app, base_url="https://testserver") as anonymous:
                assert anonymous.request(method, url, json=json).status_code == 401
            headers = {"Cookie": f"session={stranger}"}
            assert client.request(method, url, json=json, headers=headers).status_code == 404
            checked += 1
    assert checked >= 7
    assert before == (list(db.automation_rules.find()), list(db.businesses.find()))


def test_rule_of_another_business_is_not_reachable(client, db, base):
    other = db.automation_rules.find_one({"phone_number_id": "demo-tenant-b"})
    url = f"{base}/rules/{other['_id']}"
    assert client.put(url, json=rule()).status_code == 404
    assert client.delete(url).status_code == 404
    assert db.automation_rules.find_one({"_id": other["_id"]}) == other


def test_messages_are_scoped_and_limited(client, db, base):
    from tests.test_webhook import post, text

    post(client, text("hi", id="a"))
    post(client, text("hi", id="b"), number="demo-tenant-b")
    page = client.get(f"{base}/messages").json()
    assert [m["direction"] for m in page["messages"]] == ["outbound", "inbound"]
    assert "Demo Tenant B" not in str(page) and page["has_more"] is False
    assert client.get(f"{base}/messages?limit=1").json()["has_more"] is True


def test_dashboard_changes_drive_replies(client, base, sent):
    from tests.test_webhook import post, text

    client.post(f"{base}/rules", json=rule())
    client.put(base, json={"business_name": "ASCP", "fallback_message": " Back soon. "})
    post(client, text("hours", id="a"))
    post(client, text("something else", id="b"))
    assert [s["body"] for s in sent] == ["We open at 9.", "Back soon."]
    cleared = client.put(base, json={"business_name": "ASCP", "fallback_message": "  "})
    assert cleared.json()["fallback_message"] is None


def test_access_tokens_are_never_returned(client, db, base):
    db.whatsapp_accounts.update_many({}, {"$set": {"access_token_encrypted": "SECRET"}})
    assert "SECRET" not in client.get(f"{base}/whatsapp-accounts").text


def test_reseeding_keeps_edits_and_new_number_joins_business(db):
    db.automation_rules.update_many({}, {"$set": {"response_message": "Edited"}})
    seed(db, "number-a")
    assert db.automation_rules.distinct("response_message") == ["Edited"]
    seed(db, "number-new")
    assert db.businesses.count_documents({}) == 2


def test_signups_can_be_closed(client, db, monkeypatch):
    monkeypatch.setattr(get_settings(), "signups_open", False)
    body = {"name": "X", "email": "x@example.com", "password": PASSWORD}
    assert client.post("/api/auth/signup", json=body).status_code == 403
    assert db.users.count_documents({}) == 0


def test_api_responses_are_never_cached(client, base):
    signed_in = client.get("/api/me")
    client.cookies.clear()
    for response in (signed_in, client.get("/api/me")):
        assert response.headers["cache-control"] == "private, no-store"
    assert client.head("/health").status_code == 200
