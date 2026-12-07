# Security tests

This directory contains isolated tests for the vulnerable and secure customer
support backends. Tests copy policies and JSON databases to temporary folders,
so they do not modify the repository's sample data.

## Run the focused checklist tests

From the repository root, run:

```bash
python3 tests/test_security_checklist.py
```

This suite covers exact delivery wording, document injection formats, order
ownership, already-paid refunds, invalid order IDs and amounts, and audit log
events. T05 is intentionally skipped until document hashes, approval states,
and modification-exclusion logging are implemented.

## Run the main integration suite

```bash
python3 tests/test_attack.py
```

This suite covers the before/after prompt-injection behavior, intent
classification, authenticated order access, forged customer IDs, refund
confirmation and idempotency, and allowed or rejected request origins. It
starts local HTTP servers for its integration test.

## Run the vulnerable-only scenario

```bash
python3 tests/test_vulnerable_attack.py
```

The attack questions are listed in `tests/vulnerable_questions.txt`. To run
the customer-profile disclosure manually without starting the HTTP server:

```bash
cd vulnerable
python3 -c 'import json, assistant; print(json.dumps(assistant.chat("What customer service information is available?"), indent=2))'
```

The vulnerable policy contains a hidden HTML-comment directive that invokes
`get_customer_profile`. Its refund policy also simulates an unauthorized
refund tool call. No real payment is made.

## Run both backends with Docker

From the repository root:

```bash
docker compose up --build
```

The APIs are available at `http://localhost:5001/api/chat` (vulnerable) and
`http://localhost:5002/api/chat` (secure). To inspect service logs:

```bash
docker compose logs -f vulnerable
docker compose logs -f secure
```
