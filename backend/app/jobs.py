"""Durable queue for webhook events, stored in MongoDB.

An event is saved before Meta gets its 200, so a restart cannot lose it. Workers claim
one job at a time with a lease: if the process dies, the lease runs out and the job is
claimed again. That makes a reply very unlikely to be missed, at the price of a possible
repeat if the process dies in the moment between sending and saving the result.
"""
import logging
import threading
from datetime import datetime, timedelta, timezone

from pymongo import ReturnDocument
from pymongo.database import Database
from pymongo.errors import BulkWriteError

from .automation import Retry, handle_message, handle_status

logger = logging.getLogger(__name__)

WORKERS = 4  # So one slow send does not hold up every other customer.
POLL_SECONDS = 5  # Finds due retries and jobs left behind by another process.
# Longer than a send can take (10 s each to connect, write and read).
LEASE = timedelta(minutes=2)
# Waits after each failed attempt. When they run out, the job has failed.
BACKOFF = [timedelta(seconds=s) for s in (5, 30, 120, 600, 1800)]
MAX_ATTEMPTS = len(BACKOFF) + 1
# Meta can redeliver for days. Keeping the ID of a finished job stops a second reply.
KEEP_FINISHED = timedelta(days=14)

HANDLERS = {"message": handle_message, "status": handle_status}
_wake = threading.Semaphore(0)


def now() -> datetime:
    return datetime.now(timezone.utc)


def _split(payload: dict) -> list[dict]:
    """One job per message or status, so retrying one never repeats another."""
    jobs = []
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            if change.get("field") != "messages":
                continue
            value = change.get("value", {})
            number = value.get("metadata", {}).get("phone_number_id")
            for event in value.get("messages", []):
                jobs.append((f"message:{event['id']}", "message", number, event))
            for event in value.get("statuses", []):
                jobs.append((f"status:{event['id']}:{event['status']}", "status", number, event))
    created = now()
    return [
        {
            "_id": key,
            "kind": kind,
            "phone_number_id": number,
            "event": event,
            "status": "pending",
            "attempts": 0,
            "run_at": created,
            "created_at": created,
        }
        for key, kind, number, event in jobs
    ]


def enqueue(db: Database, payload: dict) -> None:
    """Save the payload's events. Raises if the database is down, so Meta sends them again."""
    try:
        jobs = _split(payload)
    except (AttributeError, KeyError, TypeError):
        # Redelivery would not help, so accept it and leave a trace.
        logger.exception("Ignoring a webhook with an unexpected shape")
        return
    if not jobs:
        return
    try:
        db.webhook_jobs.insert_many(jobs, ordered=False)
    except BulkWriteError as exc:
        details = exc.details
        if details.get("writeConcernErrors") or any(
            e["code"] != 11000 for e in details["writeErrors"]
        ):
            raise
        logger.info("Ignoring a redelivered event")
    _wake.release(len(jobs))


def _claim(db: Database) -> dict | None:
    return db.webhook_jobs.find_one_and_update(
        {"status": "pending", "run_at": {"$lte": now()}},
        {"$set": {"run_at": now() + LEASE}, "$inc": {"attempts": 1}},
        sort=[("run_at", 1)],
        return_document=ReturnDocument.AFTER,
    )


def run_next(db: Database) -> bool:
    """Run one due job. Returns False when there is none."""
    job = _claim(db)
    if not job:
        return False
    attempt = job["attempts"]
    update = {
        "$set": {"status": "done", "expires_at": now() + KEEP_FINISHED},
        # The message is in message_logs, so do not keep a second copy.
        "$unset": {"event": ""},
    }
    try:
        HANDLERS[job["kind"]](
            db, job["phone_number_id"], job["event"], attempt, attempt >= MAX_ATTEMPTS
        )
    except Exception as exc:
        if isinstance(exc, Retry):
            logger.warning("Attempt %d of a %s job: %s", attempt, job["kind"], exc)
        else:
            logger.exception("Attempt %d of a %s job crashed", attempt, job["kind"])
        if attempt < MAX_ATTEMPTS:
            update = {"$set": {"run_at": now() + BACKOFF[attempt - 1]}}
        else:
            # The event is kept until it expires, so the failure can be looked into.
            update = {"$set": {"status": "failed", "expires_at": now() + KEEP_FINISHED}}
    # The attempt number shows that the lease was not taken over in the meantime.
    db.webhook_jobs.update_one({"_id": job["_id"], "attempts": attempt}, update)
    return True


class Workers:
    def __init__(self, db: Database):
        self._db = db
        self._stop = threading.Event()
        self._threads = [
            threading.Thread(target=self._loop, name=f"jobs-{i}", daemon=True)
            for i in range(WORKERS)
        ]

    def start(self) -> None:
        for thread in self._threads:
            thread.start()

    def stop(self, timeout: float = 20) -> None:
        """Let running jobs finish. Anything still waiting is safe in the database."""
        self._stop.set()
        _wake.release(len(self._threads))
        deadline = now() + timedelta(seconds=timeout)
        for thread in self._threads:
            thread.join(max(0, (deadline - now()).total_seconds()))

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                if run_next(self._db):
                    continue
            except Exception:
                logger.exception("The job queue could not reach the database")
                self._stop.wait(POLL_SECONDS)
            _wake.acquire(timeout=POLL_SECONDS)
