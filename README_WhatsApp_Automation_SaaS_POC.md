# WhatsApp Automation SaaS POC

## Project overview

Build a multi-tenant SaaS application that lets independent businesses
connect their WhatsApp Business Platform accounts, configure
message-triggered automations, and receive automated replies to incoming
WhatsApp messages.

The intended customer experience is:

1.  A business user registers in the SaaS.
2.  The user subscribes to a plan (subscription billing is a later
    milestone).
3.  The user selects **Connect WhatsApp**.
4.  The user completes Meta's official WhatsApp Embedded Signup flow and
    authorizes the relevant business assets.
5.  The SaaS stores the resulting account identifiers and securely
    manages the authorized credentials.
6.  The business configures rules such as
    `message equals "Hi" -> send welcome reply`.
7.  Incoming WhatsApp messages arrive through Meta webhooks, are mapped
    to the correct tenant, matched against that tenant's rules, and
    answered through the WhatsApp Cloud API.

The longer-term goal is a multi-customer product. The first goal is a
working proof of concept using Meta's test assets and then a controlled
first-business integration.

## Current project context

### Business and Meta setup

-   A Meta Business Portfolio / business profile has been created with
    the name **AS Cooling Point**.
-   The business belongs to a friend. Use of this business identity and
    its Meta assets must be explicitly authorized and must reflect a
    genuine business relationship. Do not represent the user's
    independent product as owned by AS Cooling Point unless that is
    actually the arrangement.
-   A Meta Developer App has been created for this project.
-   During app creation, the WhatsApp use case ("Connect with customers
    through WhatsApp") was selected.
-   The app creation flow displayed "Publishing requirements --- No
    requirements identified." This was only the status of the selected
    use case at that point; it is not production approval or a grant of
    Advanced Access.
-   The app dashboard has reached the WhatsApp API setup / Quickstart
    page.
-   The visible Quickstart page includes:
    -   a **Send message** action for the test API request,
    -   **Configure webhooks**,
    -   **Add phone number**,
    -   **Add payment method**.
-   It is not yet confirmed that the test message was sent successfully
    or received.
-   No public webhook endpoint has yet been confirmed as implemented.
-   No customer Embedded Signup flow has yet been implemented.
-   No Tech Provider / production onboarding approval has been
    confirmed.

### Unknowns to confirm

-   Whether the AS Cooling Point Meta Business Portfolio is verified.
-   Whether the friend has granted the user the appropriate Meta
    Business / app roles.
-   Whether the business is a registered company, LLP, partnership,
    proprietorship, or another form, and what legal name appears on its
    official documents.
-   Whether AS Cooling Point is intended to own/operate the SaaS, or
    whether it is only providing a first-party test business. This
    distinction must be resolved before verification or production
    onboarding.
-   Whether the Meta Developer App is associated with the correct
    Business Portfolio.
-   Whether the WhatsApp test message succeeds.
-   Whether the target first customer number needs WhatsApp Business App
    Coexistence. Coexistence eligibility and the current onboarding path
    must be checked against current Meta documentation.
-   The actual app ID, configuration ID, WABA ID, phone-number ID, API
    version, domain, and webhook URL are not recorded in this README.
    Obtain them from the Meta dashboard; do not invent them or place
    secrets in this file.

## Product scope

### POC scope

1.  Use Meta's WhatsApp Cloud API test number and a verified test
    recipient.
2.  Send a test template message.
3.  Implement a FastAPI webhook verification endpoint.
4.  Implement a webhook POST endpoint that validates Meta signatures and
    parses incoming message events.
5.  Log incoming messages safely.
6.  Implement a basic keyword / exact-match automation rule.
7.  Send an automated response through the Cloud API.
8.  Identify the receiving WhatsApp phone-number ID and map it to a
    business record.
9.  Demonstrate tenant separation with at least two seeded test tenants,
    even if only one real WhatsApp test asset is connected initially.

### Later production SaaS scope

-   Meta's currently applicable Tech Provider / provider onboarding
    requirements.
-   Business verification and app ownership alignment.
-   Facebook Login for Business and WhatsApp Embedded Signup
    configuration.
-   Required App Review and Advanced Access permissions.
-   Secure authorization-code exchange on the backend.
-   Customer WABA and phone-number discovery / asset authorization.
-   Per-customer WABA webhook subscription.
-   Eligible WhatsApp Business App Coexistence onboarding, if required.
-   Subscription billing and plan enforcement.
-   Message templates, analytics, audit logs, support tooling, retries
    and operational monitoring.

Do not treat the POC test number as a customer production number. Do not
assume a customer can connect an existing WhatsApp Business App number
unless the current Meta Coexistence eligibility and onboarding
requirements are met.

## Suggested architecture

Use the following stack unless the developer has a strong reason to
propose an alternative:

-   **Frontend:** React
-   **Backend:** Python + FastAPI
-   **Database:** MongoDB
-   **Background processing:** Redis + Celery or another reliable queue
    (optional for the earliest POC, recommended before production)
-   **WhatsApp integration:** Meta WhatsApp Cloud API
-   **Deployment:** Any HTTPS-capable hosting provider; choose after
    local POC design

High-level message flow:

``` text
Business user
    |
    v
React SaaS dashboard
    |
    v
FastAPI backend -------- MongoDB
    |                       |
    |                       +-- tenants / businesses
    |                       +-- WhatsApp account mappings
    |                       +-- automation rules
    |                       +-- message logs
    |
    +------ Meta Embedded Signup (later production milestone)
    |
    +------ WhatsApp Cloud API
                  |
                  v
          Meta WhatsApp webhooks
                  |
                  v
          FastAPI webhook endpoint
                  |
          Resolve tenant by receiving
          phone_number_id / WABA mapping
                  |
          Match tenant's active rule
                  |
          Send reply through Cloud API
```

## Suggested MongoDB collections

These are initial design suggestions, not an existing implementation.

### `users`

``` json
{
  "_id": "ObjectId",
  "name": "Example User",
  "email": "user@example.com",
  "password_hash": "...",
  "created_at": "ISODate"
}
```

### `businesses`

``` json
{
  "_id": "ObjectId",
  "owner_user_id": "ObjectId",
  "business_name": "Example Business",
  "status": "active",
  "created_at": "ISODate"
}
```

### `whatsapp_accounts`

``` json
{
  "_id": "ObjectId",
  "business_id": "ObjectId",
  "waba_id": "...",
  "phone_number_id": "...",
  "display_phone_number": "...",
  "access_token_encrypted": "...",
  "connection_status": "pending",
  "onboarding_mode": "cloud_api",
  "created_at": "ISODate"
}
```

### `automation_rules`

``` json
{
  "_id": "ObjectId",
  "business_id": "ObjectId",
  "phone_number_id": "...",
  "trigger_type": "exact_match",
  "trigger_value": "hi",
  "response_type": "text",
  "response_message": "Hello! Welcome to our business.",
  "is_active": true,
  "created_at": "ISODate"
}
```

### `message_logs`

``` json
{
  "_id": "ObjectId",
  "business_id": "ObjectId",
  "phone_number_id": "...",
  "customer_wa_id": "...",
  "direction": "inbound",
  "message_type": "text",
  "message_text": "Hi",
  "meta_message_id": "...",
  "status": "received",
  "created_at": "ISODate"
}
```

All tenant-owned queries and mutations must be scoped by the
authenticated user's authorized `business_id`. Never trust a
client-supplied business ID without checking access. Add unique indexes
for relevant Meta identifiers and idempotency handling for webhook
events.

## Implementation milestones

### Milestone 0 --- Confirm Meta setup

1.  Sign in to Meta for Developers and open the created app.
2.  Confirm the app is associated with the intended Business Portfolio.
3.  Open the WhatsApp API Setup / Quickstart page.
4.  Add a test recipient if the UI requires it and complete recipient
    verification.
5.  Use the **Send message** action.
6.  Confirm receipt on the recipient's WhatsApp.
7.  Record the non-secret identifiers needed for development:
    -   Meta App ID
    -   WABA ID for the test account
    -   Phone Number ID for the test number
    -   selected Graph API version
8.  Never commit access tokens or the App Secret. Store secrets in
    environment variables / a secret manager.

### Milestone 1 --- Minimal Cloud API send

Create a backend service that sends a test message using the official
Graph API endpoint and the test phone-number ID. Keep the token
server-side. Add timeout handling and safe error logging. Do not log
bearer tokens.

### Milestone 2 --- Webhook

Implement:

-   `GET /webhooks/whatsapp` for Meta webhook challenge verification.
-   `POST /webhooks/whatsapp` for events.
-   Verification of `X-Hub-Signature-256` using the Meta App Secret and
    the raw request body.
-   Parsing of incoming messages and delivery/status events.
-   Idempotency / duplicate-event handling.
-   Fast acknowledgement (HTTP 200) and queue heavier work if needed.

Do not deploy a placeholder webhook URL or subscribe to events until the
endpoint is reachable over HTTPS.

### Milestone 3 --- Automation engine

-   Normalize inbound text for matching.
-   Resolve the receiving phone-number ID to the correct tenant/account.
-   Fetch only that tenant's active rules.
-   Start with exact match and contains match.
-   Define fallback behavior when no rule matches.
-   Send a reply through the Cloud API.
-   Log inbound and outbound messages with provider message IDs and
    statuses.

### Milestone 4 --- Basic dashboard

Build a simple UI to:

-   Sign up / log in.
-   Create a business profile.
-   View connected WhatsApp account status.
-   Create, edit, enable and disable rules.
-   View recent message logs.

### Milestone 5 --- Multi-tenant and security hardening

-   Enforce tenant isolation on every API route and database operation.
-   Encrypt tokens at rest and restrict token access.
-   Implement role-based access and audit logging.
-   Verify webhook signatures.
-   Add rate limits, retries, queueing and monitoring.
-   Handle token revocation / expired credentials and disconnection.
-   Add privacy, data retention and deletion workflows.

### Milestone 6 --- Production onboarding

Before building or advertising customer onboarding, check the latest
official Meta documentation and dashboard for:

-   Tech Provider eligibility and onboarding process currently
    applicable to this app and business.
-   Business verification and the legal entity that owns the app.
-   Facebook Login for Business configuration and current WhatsApp
    Embedded Signup version.
-   Required permissions and Advanced Access / App Review.
-   Current customer asset-sharing and token-exchange requirements.
-   Per-WABA webhook subscription.
-   Coexistence eligibility if customers need to keep using their
    existing WhatsApp Business App number.
-   Current WhatsApp Platform messaging, template and pricing rules.

Potential permissions to investigate include
`whatsapp_business_management` and `whatsapp_business_messaging`;
`business_management` may also be required by the selected Embedded
Signup flow. Confirm the exact current requirements from Meta before
requesting access. Do not assume the permission list or flow is
unchanged.

## Important platform and compliance considerations

-   Customers must authorize your app through Meta's official flow.
    Never ask for their Facebook or WhatsApp passwords.
-   Only connect business assets the customer is authorized to
    administer.
-   Do not use AS Cooling Point's business documents as a borrowed
    identity for an unrelated product. The company must genuinely own,
    operate, or authorize the relevant app and service arrangement.
-   WhatsApp business-initiated messaging, templates, opt-in and
    customer-service-window rules must be followed.
-   Meta's API charges and the SaaS subscription fee are separate.
-   Coexistence is not automatically available to every number or every
    provider. Validate eligibility with current Meta documentation.
-   Do not put App Secret, access tokens, customer phone numbers, or
    other credentials in source control, README files, screenshots, or
    client-side JavaScript.
-   Use current official Meta documentation. Meta's dashboard and
    product requirements can change; verify current API versions and
    onboarding steps instead of relying on older tutorials.

## Information to collect from the project owner

Do not ask for secrets. Ask only for non-sensitive configuration or
status:

-   Is the Meta Business Portfolio verified?
-   Is the Developer App associated with the correct Business Portfolio?
-   Did the test message arrive?
-   Is a public HTTPS domain available?
-   Is the target first number a Cloud API number or an existing
    WhatsApp Business App number?
-   Is AS Cooling Point genuinely the operating/owning business for the
    SaaS, or is it only the first test business?
-   Preferred deployment environment.

## Instructions for the next AI developer (Claude)

Please continue from the current state; do not restart the Meta setup or
assume steps are complete when they are not.

1.  First, inspect the current Meta dashboard state based on the owner's
    next screenshot or description.
2.  Guide the owner one screen at a time and clearly distinguish actions
    that are safe for a test app from actions that affect a real
    business phone number.
3.  First confirm that the test message succeeds. Then build the FastAPI
    webhook and a minimal automated reply.
4.  If code is requested, propose a clean React + FastAPI + MongoDB
    project structure, `.env.example` with placeholder values only, and
    runnable implementation steps.
5.  Do not request or expose App Secrets, access tokens, passwords, or
    private business documents.
6.  Do not claim that Tech Provider status, Business Verification, App
    Review, Advanced Access, or Coexistence is approved unless the owner
    provides evidence from Meta.
7.  Before production Embedded Signup, verify the latest Meta official
    documentation and the exact requirements applicable to this app.
8.  Keep the first POC small: test send → webhook receive → rule match →
    automated reply. Add subscription billing and full SaaS onboarding
    only after this core flow works.

## Official Meta resources

-   Meta for Developers: https://developers.facebook.com/
-   Developer Apps: https://developers.facebook.com/apps/
-   WhatsApp Business Platform documentation:
    https://developers.facebook.com/docs/whatsapp/
-   Embedded Signup documentation:
    https://developers.facebook.com/docs/whatsapp/embedded-signup/
-   Cloud API webhooks:
    https://developers.facebook.com/docs/whatsapp/cloud-api/webhooks/
-   Meta Business Suite: https://business.facebook.com/

------------------------------------------------------------------------

**Current next action:** In the Meta app's WhatsApp API Setup /
Quickstart page, send the test message to an authorized test recipient
and confirm whether it arrives. Then proceed to the webhook POC.
