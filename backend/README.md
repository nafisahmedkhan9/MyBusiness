# Backend (POC)

Receives WhatsApp webhooks, finds the tenant, matches a rule and replies. Also
serves the dashboard API under `/api`.
Run everything from this folder in PowerShell. MongoDB must be running.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env      # then fill in .env
.\.venv\Scripts\python -m pytest
.\.venv\Scripts\python -m app.seed
.\.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

In a second terminal: `ngrok http 8000`. In Meta's **Configure webhooks**, use
`https://<ngrok-host>/webhooks/whatsapp` and your `WEBHOOK_VERIFY_TOKEN`, then
subscribe to `messages`.

Restart the server after changing `.env`. A failed reply with code 190 means the
access token has expired.

## Dashboard access

Sign up in the dashboard (see `../frontend/README.md`), then link your account to
the business that owns the number in `.env`:

```powershell
.\.venv\Scripts\python -m app.add_member you@example.com
```

Every `/api/businesses/{business_id}` route must take the `Business` dependency,
which checks membership. A test covers all of them.

## Account emails

New users must confirm their email before they can use a business, and can reset a
forgotten password. Emails go through [Brevo](https://www.brevo.com)'s HTTPS API,
because Render's free plan blocks SMTP. To turn this on:

1. In Brevo, add and verify a sender address, then create an API key.
2. In Brevo's Security > Authorized IPs, deactivate blocking for API keys. Render's
   outgoing address can change, and Brevo would reject it.
3. Set `BREVO_API_KEY`, `EMAIL_FROM` and `APP_URL`, then restart.

With the key blank, nobody has to confirm and password reset is unavailable. Once it
is set, accounts that existed before must confirm too: they get a button for it.

## Before production

- A durable queue instead of in-process background tasks
- Encrypted per-tenant access tokens
- Shared (Redis) login throttling, plus signup limits
