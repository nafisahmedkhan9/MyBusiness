"""Settings must be in place before the app is imported."""
import itertools
import os
import uuid

os.environ.update(
    META_APP_SECRET="test-secret",
    WHATSAPP_ACCESS_TOKEN="test-token",
    WHATSAPP_PHONE_NUMBER_ID="number-a",
    GRAPH_API_VERSION="v1.0",
    WEBHOOK_VERIFY_TOKEN="test-verify",
    # Blank, so a real key in .env can never send mail from a test.
    BREVO_API_KEY="",
    EMAIL_FROM="",
    # Always local, so tests never touch the live database named in .env.
    MONGODB_URI="mongodb://localhost:27017",
    MONGODB_DB=f"whatsapp_poc_test_{uuid.uuid4().hex}",
)

import httpx
import pytest
from fastapi.testclient import TestClient

from app import auth, jobs
from app.db import get_db
from app.main import app
from app.seed import seed


@pytest.fixture
def db():
    db = get_db()
    assert db.name.startswith("whatsapp_poc_test_")
    seed(db, "number-a")
    yield db
    db.client.drop_database(db.name)


@pytest.fixture
def sent(monkeypatch):
    calls = []
    ids = itertools.count(1)  # Unique even when workers send at the same time.

    def fake_post(url, *, headers, json, timeout):
        calls.append({"url": url, "to": json["to"], "body": json["text"]["body"]})
        return httpx.Response(200, json={"messages": [{"id": f"out-{next(ids)}"}]})

    monkeypatch.setattr("app.whatsapp.httpx.post", fake_post)
    return calls


@pytest.fixture
def client(db, sent, monkeypatch):
    auth._failures.clear()
    # Tests run jobs themselves, so results do not depend on timing.
    monkeypatch.setattr(jobs.Workers, "start", lambda self: None)
    monkeypatch.setattr(jobs.Workers, "stop", lambda self: None)
    # https, because the session cookie is Secure.
    with TestClient(app, base_url="https://testserver") as client:
        yield client
