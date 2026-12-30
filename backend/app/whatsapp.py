import httpx

from .config import get_settings


# Meta's temporary errors: rate limits, and faults on its side.
TEMPORARY_CODES = {1, 2, 4, 80007, 130429, 131000, 131016, 131056}
# The connection was never made, so the message cannot have been sent.
NOT_SENT = (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout)


class SendError(Exception):
    """A failed send. The message is safe to log: it never contains the token."""

    def __init__(self, message: str, can_retry: bool = False):
        super().__init__(message)
        self.can_retry = can_retry


def send_text(phone_number_id: str, to: str, body: str) -> str:
    """Send a text message and return Meta's message ID."""
    settings = get_settings()
    # The POC uses one token from .env. Per-tenant encrypted tokens come later.
    token = settings.whatsapp_access_token.get_secret_value()
    try:
        response = httpx.post(
            f"https://graph.facebook.com/{settings.graph_api_version}/{phone_number_id}/messages",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "messaging_product": "whatsapp",
                "recipient_type": "individual",
                "to": to,
                "type": "text",
                "text": {"body": body},
            },
            timeout=10,
        )
    except httpx.HTTPError as exc:
        if isinstance(exc, NOT_SENT):
            raise SendError(f"network error: {type(exc).__name__}", can_retry=True) from exc
        # It may have been sent, and a retry could repeat it to the customer.
        raise SendError(f"no answer from WhatsApp ({type(exc).__name__}); may have been sent") from exc

    can_retry = response.status_code == 429 or response.status_code >= 500
    try:
        data = response.json()
        if response.is_success:
            return data["messages"][0]["id"]
        error = data["error"]
        detail = f"code={error.get('code')} message={error.get('message')}"
        can_retry = can_retry or error.get("code") in TEMPORARY_CODES
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        detail = "unexpected response"
    raise SendError(f"HTTP {response.status_code} {detail}", can_retry)
