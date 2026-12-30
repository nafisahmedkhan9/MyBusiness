"""Account emails, sent through Brevo's HTTPS API (Render's free plan blocks SMTP)."""

import httpx

from .config import get_settings


class MailError(Exception):
    """A failed send. The message is safe to log: it never contains the key or the link."""


def send_email(to: str, subject: str, text: str) -> None:
    settings = get_settings()
    try:
        response = httpx.post(
            "https://api.brevo.com/v3/smtp/email",
            headers={"api-key": settings.brevo_api_key.get_secret_value()},
            json={
                "sender": {"name": settings.email_from_name, "email": settings.email_from},
                "to": [{"email": to}],
                "subject": subject,
                "textContent": text,
            },
            timeout=10,
        )
    except httpx.HTTPError as exc:
        raise MailError(f"network error: {type(exc).__name__}") from exc
    if response.is_success:
        return
    try:
        data = response.json()
        detail = f"code={data.get('code')} message={data.get('message')}"
    except (ValueError, AttributeError):
        detail = "unexpected response"
    raise MailError(f"HTTP {response.status_code} {detail}")
