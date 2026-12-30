"""The queue: nothing is lost, and customers do not get repeated replies."""
import time
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from fastapi.testclient import TestClient
from pymongo.errors import ServerSelectionTimeoutError

from app import jobs
from app.config import get_settings
from app.main import app
from tests.test_webhook import deliver, post, text


def drain(db):
    while jobs.run_next(db):
        pass


def make_due(db):
    past = datetime.now(timezone.utc) - timedelta(seconds=1)
    db.webhook_jobs.update_many({"status": "pending"}, {"$set": {"run_at": past}})


def outbound(db):
    return db.message_logs.find_one({"direction": "outbound"})


@pytest.fixture
def whatsapp(monkeypatch):
    """Answers sends from a list of results; the last one repeats."""
    results, calls = [], []

    def fake_post(url, *, json, **kwargs):
        calls.append(json["text"]["body"])
        result = results.pop(0) if len(results) > 1 else results[0]
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr("app.whatsapp.httpx.post", fake_post)
    return results, calls


OK = httpx.Response(200, json={"messages": [{"id": "out-1"}]})


def test_event_is_saved_before_the_response(client, db, sent):
    assert deliver(client, text("hi")).status_code == 200
    assert sent == [] and db.webhook_jobs.count_documents({"status": "pending"}) == 1
    drain(db)
    job = db.webhook_jobs.find_one()
    assert len(sent) == 1 and job["status"] == "done" and "event" not in job


def test_meta_is_told_to_retry_when_saving_fails(client, db, monkeypatch):
    def down(*args):
        raise ServerSelectionTimeoutError("down")

    monkeypatch.setattr("app.main.enqueue", down)
    with TestClient(app, base_url="https://testserver", raise_server_exceptions=False) as quiet:
        assert deliver(quiet, text("hi")).status_code == 500


@pytest.mark.parametrize(
    "failure",
    [
        httpx.ConnectError("down"),
        httpx.Response(503, text="oops"),
        httpx.Response(400, json={"error": {"code": 130429, "message": "Rate limit"}}),
    ],
)
def test_temporary_failure_is_retried(client, db, whatsapp, failure):
    results, calls = whatsapp
    results += [failure, OK]
    post(client, text("hi"))
    assert len(calls) == 1 and outbound(db)["status"] == "queued"
    drain(db)
    assert len(calls) == 1  # Waits before trying again.
    # The customer gets the reply that was chosen, even if the rule has changed since.
    db.automation_rules.update_many({}, {"$set": {"response_message": "New text"}})
    make_due(db)
    drain(db)
    assert len(calls) == 2 and calls[0] == calls[1]
    assert outbound(db)["status"] == "accepted" and outbound(db)["meta_message_id"] == "out-1"
    assert db.message_logs.count_documents({}) == 2


@pytest.mark.parametrize(
    "failure",
    [
        httpx.ReadTimeout("slow"),  # May have been sent.
        httpx.Response(401, json={"error": {"code": 190, "message": "Token expired"}}),
    ],
)
def test_other_failures_are_not_retried(client, db, whatsapp, failure):
    results, calls = whatsapp
    results.append(failure)
    post(client, text("hi"))
    make_due(db)
    drain(db)
    assert len(calls) == 1 and outbound(db)["status"] == "failed"


def test_gives_up_after_the_last_attempt(client, db, whatsapp):
    results, calls = whatsapp
    results.append(httpx.ConnectError("down"))
    post(client, text("hi"))
    for _ in range(jobs.MAX_ATTEMPTS + 2):
        make_due(db)
        drain(db)
    assert len(calls) == jobs.MAX_ATTEMPTS
    assert outbound(db)["status"] == "failed" and "ConnectError" in outbound(db)["error"]


@pytest.mark.parametrize("crash_at", ["choose_reply", "send_text"])
def test_crash_midway_is_resumed(client, db, sent, monkeypatch, crash_at):
    """SystemExit skips all error handling, like a killed process."""

    def die(*args):
        raise SystemExit

    with monkeypatch.context() as patch:
        patch.setattr(f"app.automation.{crash_at}", die)
        deliver(client, text("hi"))
        with pytest.raises(SystemExit):
            jobs.run_next(db)
    assert sent == [] and not jobs.run_next(db)  # The lease still holds.
    make_due(db)
    drain(db)
    assert len(sent) == 1 and outbound(db)["status"] == "accepted"
    assert db.message_logs.count_documents({}) == 2


def test_message_handled_before_the_queue_existed_is_not_answered_again(client, db, sent):
    post(client, text("hi"))
    db.webhook_jobs.delete_many({})
    post(client, text("hi"))
    assert len(sent) == 1


def test_status_that_arrives_early_is_applied_later(client, db):
    post(client, {"statuses": [{"id": "out-1", "status": "delivered"}]})
    post(client, text("hi"))
    assert outbound(db)["status"] == "accepted"
    make_due(db)
    drain(db)
    assert outbound(db)["status"] == "delivered"


def test_status_for_an_unknown_message_is_dropped(client, db):
    post(client, {"statuses": [{"id": "elsewhere", "status": "sent"}]})
    for _ in range(3):
        make_due(db)
        drain(db)
    assert db.webhook_jobs.find_one()["status"] == "done"


def test_one_bad_event_does_not_block_others(client, db, sent):
    messages = [{"id": "bad", "type": "text", "text": {"body": "hi"}}, *text("hi")["messages"]]
    assert post(client, {"messages": messages}).status_code == 200
    assert len(sent) == 1
    assert deliver(client, {"messages": ["nonsense"]}).status_code == 200


def test_real_workers_answer_each_message_once(db, sent):
    """Two sets of workers, as when a new version starts before the old one stops."""
    extra = jobs.Workers(db)
    extra.start()
    with TestClient(app, base_url="https://testserver") as client:
        for i in range(20):
            deliver(client, text("hi", id=f"in-{i}"))
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline and db.webhook_jobs.find_one({"status": "pending"}):
            time.sleep(0.05)
    extra.stop()
    assert len(sent) == 20
    assert db.message_logs.count_documents({"status": "accepted"}) == 20


def test_processing_can_be_switched_off(db, sent, monkeypatch):
    monkeypatch.setattr(get_settings(), "process_messages", False)
    started = []
    monkeypatch.setattr(jobs.Workers, "start", lambda self: started.append(1))
    with TestClient(app, base_url="https://testserver") as client:
        assert deliver(client, text("hi")).status_code == 200
    assert started == [] and db.webhook_jobs.count_documents({"status": "pending"}) == 1
