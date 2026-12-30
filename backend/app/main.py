import hashlib
import hmac
import json
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import PlainTextResponse

from .api import router
from .config import get_settings
from .db import ensure_indexes, get_db
from .jobs import Workers, enqueue

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_indexes(get_db())
    if not get_settings().email_enabled:
        logging.getLogger(__name__).warning(
            "Account emails are off: no password reset, and addresses are not verified"
        )
    if not get_settings().process_messages:
        yield
        return
    workers = Workers(get_db())
    workers.start()
    yield
    await run_in_threadpool(workers.stop)


app = FastAPI(title="WhatsApp Automation SaaS POC", lifespan=lifespan)
app.include_router(router)


@app.middleware("http")
async def never_cache_api(request: Request, call_next):
    """Vercel's CDN sits in front of /api, and responses are private to one user."""
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "private, no-store"
    return response


# HEAD too, because uptime monitors often use it.
@app.api_route("/health", methods=["GET", "HEAD"], include_in_schema=False)
def health():
    return {"status": "ok"}


@app.get("/webhooks/whatsapp", response_class=PlainTextResponse)
def verify_webhook(
    mode: str = Query("", alias="hub.mode"),
    token: str = Query("", alias="hub.verify_token"),
    challenge: str = Query("", alias="hub.challenge"),
):
    expected = get_settings().webhook_verify_token.get_secret_value()
    if mode != "subscribe" or not hmac.compare_digest(token.encode(), expected.encode()):
        raise HTTPException(403, "Verification failed")
    return challenge


@app.post("/webhooks/whatsapp")
async def receive_webhook(request: Request):
    body = await request.body()
    secret = get_settings().meta_app_secret.get_secret_value()
    expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    received = request.headers.get("X-Hub-Signature-256", "")
    if not hmac.compare_digest(received.encode(), expected.encode()):
        raise HTTPException(403, "Invalid signature")
    try:
        payload = json.loads(body)
    except ValueError:
        raise HTTPException(400, "Invalid JSON")
    # Saved before the 200. If saving fails, the error makes Meta deliver it again.
    await run_in_threadpool(enqueue, get_db(), payload)
    return {"status": "ok"}
