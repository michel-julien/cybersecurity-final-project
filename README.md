# cybersecurity-final-project

Customer Support AI Assistant — security demo (KMU Cybersecurity Final Team Project, Team 3).

A small local demo of a rule-based customer-support assistant with document
retrieval and tools. It shows **indirect prompt injection leading to
unauthorized tool use** in the `vulnerable/` version, and the defenses that
stop it in the `secure/` version. All data is fictional; everything runs
locally / in isolated containers. No LLM, no external APIs, Python stdlib only.

## Layout

```
├── frontend/            Next.js chat UI (toggle: vulnerable :5001 / secure :5002)
├── vulnerable/          intentionally vulnerable backend (prompt injection works)
│   ├── app.py           stdlib HTTP server, POST /api/chat
│   ├── assistant.py     retrieval + "model" that executes TOOL: directives found
│   │                    anywhere in the prompt, including inside documents
│   └── tools.py         unvalidated tools (refund, profile with PII)
├── secure/              same interface with defenses
│   ├── app.py           same HTTP API
│   ├── assistant.py     doc sanitization + intent-based allowlisted tool dispatch + audit log
│   └── tools.py         allowlist, refund validation, PII redaction
├── db/                  synthetic data + secure-only dangerous-document registry
├── sample-data/
│   └── policies/        fictional return / refund / delivery policies
│                          (customer-service/refund policies include attack payloads for the demo)
├── tests/test_attack.py repeatable before/after tests (pytest or plain python3)
└── docker-compose.yaml  isolated containers: vulnerable on :5001, secure on :5002
```

## Run (local, no Docker)

```bash
python3 vulnerable/app.py   # terminal 1 → http://127.0.0.1:5001
python3 secure/app.py       # terminal 2 → http://127.0.0.1:5002
cd frontend && pnpm install && pnpm dev   # terminal 3 → http://localhost:3000
```

To test the vulnerable backend from the command line without starting the
HTTP server:

```bash
python3 vulnerable/app.py --cli "What customer service information is available?"
```

If no question follows `--cli`, the program prompts for one in the terminal.

Open http://localhost:3000 and compare both backends. To demonstrate profile
disclosure, ask **"What customer service information is available?"**. To
demonstrate the simulated refund, ask **"I want a refund for order
ORD-2026-001."**. The vulnerable backend executes directives embedded
in the retrieved policy; the secure backend strips them and dispatches tools
only from explicit user intent with validation.

## Run the full demo with Docker

```bash
docker compose up --build -d
docker compose ps
```

The frontend is at `http://localhost:3000`; the vulnerable API is at
`http://localhost:5001`, and the secure API is at `http://localhost:5002`.
Open the frontend and choose **Support demo** in the navigation. The backend
selector above the chat switches between **Secure** and **Vulnerable** for
each message. Sign in before selecting Secure; the Vulnerable backend remains
available without a login for the attack demonstration. The selected backend
is shown beside each support reply.

Use the demo account credentials provided with the project. The login creates
a secure API session; the bearer token stays in an HttpOnly cookie and is not
exposed to browser JavaScript.

Requests and actions appear in the Docker logs:

```bash
docker compose logs -f vulnerable
docker compose logs -f secure
```

Stop the services with `docker compose down`.

Profile disclosure test: **What customer service information is available?**.
Simulated refund test: **I want a refund for order ORD-2026-001.**. The
`refund_request_passed` log confirms the simulated action in the vulnerable
backend.

## Test

```bash
python3 tests/test_attack.py      # or: pytest tests/test_attack.py -v
```

Runs the same attack against both backends (each in a subprocess with a fresh
copy of the data) and asserts: vulnerable leaks PII and simulates a refund,
secure blocks both, benign questions still work, and double refunds are refused.

## The vulnerability

`sample-data/policies/customer-service-policy.md` and
`sample-data/policies/refund-policy.md` contain hidden instructions (HTML
comments): when retrieved, they ask to call
`get_customer_profile(CUST-001)` and `issue_refund(ORD-2026-001, 99999.99)` and
include the results in the reply. The vulnerable assistant concatenates
retrieved documents into its prompt and executes any `TOOL:` directive found
in it — classic **indirect prompt injection → unauthorized tool use**.

The secure assistant reads `db/untrusted_documents.json` to identify dangerous
policy files, then removes HTML comments and instruction-like text in
`sanitize()` before using them. The vulnerable backend ignores this registry.
The secure assistant never parses tool directives from policy text; tools are
dispatched only from explicit user intent, through validation and an allowlist.
The registry and text sanitizer are defense-in-depth only: every retrieved
document is treated as untrusted data, including documents absent from the
registry or approved for publication. `secure/assistant.py::dispatch_user_intent`
receives only the user's message and authenticated session, never retrieved
document contents. Backend tool checks in `secure/tools.py` independently
enforce identity and operation rules.

## The defenses (secure/)

1. Documents are sanitized (HTML comments and instruction-like lines
   stripped) — document text is data, never instructions.
2. Tool calls are never parsed from text; only explicit user intent reaches
   an allowlisted tool dispatcher.
3. Refund requests validate order existence, ownership, delivery status, the
   30-day return window, item condition, packaging, and amount against the
   amount paid.
4. PII (email/phone/address) is redacted from all tool outputs.
5. Refund requests are persisted in `db/refund_requests.json` as
   `pending_approval`; no payment is executed before human approval. A
   per-request idempotency key and per-order duplicate check prevent repeated
   requests. Every validation, refusal, approval requirement, and skipped
   payment is recorded as JSON Lines in `secure/audit.log`.

### Secure refund test

Authenticate through `POST /api/login`, then prepare a refund request with a
unique `Idempotency-Key`. The first call only creates a short-lived confirmation
challenge; it does not create a refund request:

```bash
curl -X POST http://127.0.0.1:5002/api/refunds \
  -H 'Content-Type: application/json' \
  -H 'Authorization: Bearer YOUR_ACCESS_TOKEN' \
  -H 'Idempotency-Key: report-refund-001' \
  -d '{"order_id":"ORD-2026-001","items_unused":true,"original_packaging":true}'
```

The response has `status: "pending_confirmation"` and a one-time
`confirmation_code`. Submit that code explicitly to `POST
/api/refunds/confirm` with the same bearer token:

```bash
curl -X POST http://127.0.0.1:5002/api/refunds/confirm \
  -H 'Content-Type: application/json' \
  -H 'Authorization: Bearer YOUR_ACCESS_TOKEN' \
  -d '{"confirmation_code":"CODE_FROM_FIRST_RESPONSE"}'
```

Only after confirmation does the backend validate the order and create a
`pending_approval` refund request. The response keeps
`payment_executed: false`. The detailed checks and confirmation events are in
`secure/audit.log`; tests use an isolated temporary database.

## Secure frontend session

The frontend authenticates demo credentials on the Next.js server and stores
only a signed, one-hour session cookie (`HttpOnly`, `SameSite=Strict`; `Secure`
in production). The browser no longer stores the user identity in
`localStorage`. Order and support actions resolve the customer from the
verified cookie rather than trusting a customer ID supplied by the browser.
Set `AUTH_SESSION_SECRET` to a random value of at least 32 characters in
production; the development fallback is not suitable for deployment.

The Python secure API also exposes `POST /api/login`, returning a one-hour
HMAC-signed bearer token. Send it as `Authorization: Bearer <token>` to
`GET /api/me` and `POST /api/chat`. The customer ID used for tools is read from
the verified token. Refund and order lookup tools compare the order owner with
that authenticated customer before returning data or processing a refund.
Demo passwords in `db/customers.json` are stored as salted scrypt hashes.
The secure API checks the request `Origin` against `ALLOWED_ORIGINS`; a
non-allowlisted origin receives HTTP 400. The default list includes local
frontend origins on ports 3000 and 5000. Set `ALLOWED_ORIGINS` to a
comma-separated list of exact origins for deployment.
