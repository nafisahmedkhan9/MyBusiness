import httpx

from .config import get_settings


class SendError(Exception):
    """A failed send. The message is safe to log: it never contains the token."""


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
        raise SendError(f"network error: {type(exc).__name__}") from exc

    try:
        data = response.json()
        if response.is_success:
            return data["messages"][0]["id"]
        error = data["error"]
        detail = f"code={error.get('code')} message={error.get('message')}"
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        detail = "unexpected response"
    raise SendError(f"HTTP {response.status_code} {detail}")
