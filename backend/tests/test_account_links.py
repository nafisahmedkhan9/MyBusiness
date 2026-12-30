import re
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from app import mailer
from app.add_member import add_member
from app.config import Settings, get_settings
from tests.test_api import PASSWORD, signup

NEW_PASSWORD = "a different password"
EMAIL = "owner@example.com"


@pytest.fixture
def mail(client, monkeypatch):
    """Email switched on, with every message captured instead of sent."""
    monkeypatch.setattr(get_settings(), "brevo_api_key", SecretStr("mail-key"))
    monkeypatch.setattr(get_settings(), "email_from", "from@example.com")
    monkeypatch.setattr(get_settings(), "app_url", "https://dash.example/")
    outbox = []
    monkeypatch.setattr(
        "app.account_links.send_email", lambda to, subject, text: outbox.append((to, text))
    )
    return outbox


def token(message, purpose):
    return re.search(rf"https://dash\.example/#{purpose}=(\S+)", message[1])[1]


def forgot(client, email=EMAIL):
    return client.post("/api/auth/forgot-password", json={"email": email})


def reset(client, value, password=NEW_PASSWORD):
    body = {"token": value, "password": password}
    return client.post("/api/auth/reset-password", json=body).status_code


def verify(client, value):
    return client.post("/api/auth/verify-email", json={"token": value}).status_code


def login(client, password):
    body = {"email": EMAIL, "password": password}
    return client.post("/api/auth/login", json=body).status_code


def test_unverified_user_is_blocked_until_confirmed(client, db, mail):
    signup(client)
    add_member(db, EMAIL, "number-a")
    me = client.get("/api/me").json()
    assert me["must_verify_email"] is True
    rules = f"/api/businesses/{me['businesses'][0]['id']}/rules"
    assert client.get(rules).status_code == 403
    assert client.post("/api/businesses", json={"business_name": "X"}).status_code == 403

    assert [to for to, _ in mail] == [EMAIL]
    value = token(mail[0], "verify")
    assert value not in str(list(db.account_links.find()))
    assert reset(client, value) == 400  # A verify link cannot change a password.
    assert verify(client, value) == 204
    assert verify(client, value) == 400
    assert client.get("/api/me").json()["must_verify_email"] is False
    assert client.get(rules).status_code == 200


def test_account_from_before_verification_can_confirm(client, db, mail):
    signup(client)
    db.users.update_many({}, {"$unset": {"email_verified": ""}})
    assert client.get("/api/me").json()["must_verify_email"] is True
    assert client.post("/api/auth/resend-verification").status_code == 204
    assert verify(client, token(mail[-1], "verify")) == 204
    assert client.post("/api/auth/resend-verification").status_code == 204
    assert len(mail) == 2  # Nothing more is sent once confirmed.


def test_reset_changes_password_and_signs_out_everywhere(client, db, mail):
    signup(client)
    for _ in range(5):
        login(client, "wrong")
    assert login(client, PASSWORD) == 429
    forgot(client, "OWNER@example.com")
    forgot(client)
    first, second = (token(m, "reset") for m in mail[1:])
    assert reset(client, first, "short") == 422  # Does not use up the link.
    assert reset(client, first) == 204
    assert client.get("/api/me").status_code == 401
    assert reset(client, first) == 400
    assert reset(client, second) == 400
    assert login(client, PASSWORD) == 401
    assert login(client, NEW_PASSWORD) == 200
    assert client.get("/api/me").json()["must_verify_email"] is False


def test_forgot_password_does_not_reveal_accounts(client, mail):
    signup(client)
    known, unknown = forgot(client), forgot(client, "nobody@example.com")
    assert (known.status_code, known.json()) == (unknown.status_code, unknown.json())
    assert [to for to, _ in mail] == [EMAIL, EMAIL]


def test_expired_links_do_not_work(client, db, mail):
    signup(client)
    forgot(client)
    past = datetime.now(timezone.utc) - timedelta(seconds=1)
    db.account_links.update_many({}, {"$set": {"expires_at": past}})
    assert verify(client, token(mail[0], "verify")) == 400
    assert reset(client, token(mail[1], "reset")) == 400


def test_emails_are_limited_per_hour(client, mail):
    signup(client)
    codes = [client.post("/api/auth/resend-verification").status_code for _ in range(3)]
    assert codes == [204, 204, 429]
    assert [forgot(client).status_code for _ in range(5)] == [202] * 5
    assert len(mail) == 3 + 3


def test_failed_send_is_reported_and_not_counted(client, db, mail, monkeypatch):
    def fail(*args):
        raise mailer.MailError("HTTP 401 code=unauthorized")

    monkeypatch.setattr("app.account_links.send_email", fail)
    signup(client)  # Still succeeds.
    for _ in range(4):
        assert client.post("/api/auth/resend-verification").status_code == 502
    assert forgot(client).status_code == 202
    assert db.account_links.count_documents({}) == 0


def test_email_off_keeps_the_app_usable(client):
    signup(client)
    assert client.post("/api/businesses", json={"business_name": "X"}).status_code == 201
    assert forgot(client).status_code == 503
    assert client.post("/api/auth/resend-verification").status_code == 503


def test_brevo_request_and_errors(mail, monkeypatch):
    calls = []
    replies = [
        httpx.Response(201, json={"messageId": "1"}),
        httpx.Response(401, json={"code": "unauthorized", "message": "bad key"}),
        httpx.Response(500, text="oops"),
    ]

    def fake_post(url, **kwargs):
        calls.append((url, kwargs))
        return replies[len(calls) - 1]

    monkeypatch.setattr("app.mailer.httpx.post", fake_post)
    mailer.send_email("to@example.com", "Subject", "Text")
    url, kwargs = calls[0]
    assert url == "https://api.brevo.com/v3/smtp/email"
    assert kwargs["headers"] == {"api-key": "mail-key"}
    assert kwargs["json"]["sender"]["email"] == "from@example.com"
    assert kwargs["json"]["to"] == [{"email": "to@example.com"}]
    for expected in ("code=unauthorized", "HTTP 500"):
        with pytest.raises(mailer.MailError, match=expected) as error:
            mailer.send_email("to@example.com", "Subject", "Text")
        assert "mail-key" not in str(error.value)


def test_half_configured_email_stops_startup():
    with pytest.raises(ValidationError):
        Settings(brevo_api_key="key", email_from="")
