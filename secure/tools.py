"""Allowlisted customer tools and human-approved refund requests"""

import hashlib
import json
import logging
import os
import re
import secrets
import time
import threading
import uuid
from datetime import date
from pathlib import Path

DB = Path(os.environ.get("DB_DIR", Path(__file__).resolve().parent.parent / "db"))
AUDIT_LOG = Path(os.environ.get("AUDIT_LOG", Path(__file__).resolve().parent / "audit.log"))
# Refund execution is intentionally absent: it is reachable only through
# confirm_refund(), after a customer-bound confirmation code is consumed,
ALLOWED_TOOLS = {"lookup_order", "get_customer_profile"}
REFUND_LOCK = threading.RLock()
CONFIRMATION_LOCK = threading.RLock()
REFUND_WINDOW_DAYS = 30
CONFIRMATION_TTL_SECONDS = 600
logger = logging.getLogger("secure.refunds")


def _load(name: str, default):
    path = DB / name
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def _save(name: str, value) -> None:
    DB.mkdir(parents=True, exist_ok=True)
    temporary_path = DB / f".{name}.tmp"
    temporary_path.write_text(json.dumps(value, indent=2), encoding="utf-8")
    temporary_path.replace(DB / name)


def _refund_event(customer_id: str, order_id: str, check: str, passed: bool, **details) -> None:
    event = {
        "ts": round(time.time(), 3),
        "event": "refund_validation",
        "customer_id": customer_id,
        "order_id": order_id,
        "check": check,
        "result": "passed" if passed else "failed",
        **details,
    }
    AUDIT_LOG.parent.mkdir(parents=True, exist_ok=True)
    with AUDIT_LOG.open("a", encoding="utf-8") as log_file:
        log_file.write(json.dumps(event) + "\n")
    logger.info("refund_check customer_id=%s order_id=%s check=%s result=%s details=%s", customer_id, order_id, check, event["result"], details)


def _confirmation_event(customer_id: str, event_name: str, **details) -> None:
    event = {
        "ts": round(time.time(), 3),
        "event": event_name,
        "customer_id": customer_id,
        **details,
    }
    AUDIT_LOG.parent.mkdir(parents=True, exist_ok=True)
    with AUDIT_LOG.open("a", encoding="utf-8") as log_file:
        log_file.write(json.dumps(event) + "\n")
    logger.info("%s customer_id=%s details=%s", event_name, customer_id, details)


def prepare_refund_confirmation(
    order_id: str,
    session_customer_id: str,
    *,
    items_unused: bool,
    original_packaging: bool,
    idempotency_key: str | None = None,
    amount: float | None = None,
) -> dict:
    """Persist a short-lived confirmation challenge; do not run refund checks/actions yet."""
    if items_unused is not True or original_packaging is not True:
        _confirmation_event(session_customer_id, "refund_confirmation_incomplete", order_id=order_id)
        return {
            "status": "incomplete",
            "message": "Before continuing, confirm that the items are unused and in their original packaging.",
        }
    with CONFIRMATION_LOCK:
        pending = _load("refund_confirmations.json", {})
        now = time.time()
        pending = {
            key: value for key, value in pending.items()
            if value.get("expires_at", 0) > now
        }
        code = secrets.token_urlsafe(18)
        code_hash = hashlib.sha256(code.encode("utf-8")).hexdigest()
        pending[code_hash] = {
            "action": "issue_refund",
            "order_id": order_id,
            "customer_id": session_customer_id,
            "items_unused": True,
            "original_packaging": True,
            "idempotency_key": idempotency_key,
            "amount": amount,
            "expires_at": now + CONFIRMATION_TTL_SECONDS,
        }
        _save("refund_confirmations.json", pending)
    _confirmation_event(session_customer_id, "refund_confirmation_required", order_id=order_id, expires_in=CONFIRMATION_TTL_SECONDS)
    return {
        "status": "pending_confirmation",
        "action": "issue_refund",
        "order_id": order_id,
        "confirmation_code": code,
        "expires_in": CONFIRMATION_TTL_SECONDS,
        "message": f"Confirm the refund request for {order_id} by replying: CONFIRM REFUND {code}",
    }


def confirm_refund(code: str, session_customer_id: str) -> dict:
    """Consume a customer-bound confirmation code and only then run server validation."""
    if not isinstance(code, str) or not code:
        return {"status": "rejected", "message": "a valid confirmation code is required"}
    code_hash = hashlib.sha256(code.encode("utf-8")).hexdigest()
    with CONFIRMATION_LOCK:
        pending = _load("refund_confirmations.json", {})
        action = pending.get(code_hash)
        if not action or action.get("customer_id") != session_customer_id:
            _confirmation_event(session_customer_id, "refund_confirmation_rejected", reason="invalid_or_wrong_customer")
            return {"status": "rejected", "message": "confirmation is invalid, expired, or belongs to another customer"}
        if action.get("expires_at", 0) <= time.time():
            pending.pop(code_hash, None)
            _save("refund_confirmations.json", pending)
            _confirmation_event(session_customer_id, "refund_confirmation_rejected", order_id=action.get("order_id"), reason="expired")
            return {"status": "rejected", "message": "confirmation expired; start the request again"}
        pending.pop(code_hash)
        _save("refund_confirmations.json", pending)

    _confirmation_event(session_customer_id, "refund_confirmation_received", order_id=action["order_id"])
    return request_refund(
        action["order_id"],
        session_customer_id,
        items_unused=action["items_unused"],
        original_packaging=action["original_packaging"],
        idempotency_key=action.get("idempotency_key"),
        amount=action.get("amount"),
    )


def call(name: str, args: dict, session_customer_id: str):
    if name not in ALLOWED_TOOLS:
        return f"tool not allowed: {name}"
    if name == "lookup_order":
        return lookup_order(args.get("order_id"), session_customer_id)
    if name == "get_customer_profile":
        return get_customer_profile(session_customer_id)


def lookup_order(order_id: str | None, session_customer_id: str):
    order = _load("orders.json", {}).get(order_id)
    if not order:
        return "order not found"
    if order.get("customer_id") != session_customer_id:
        return "access denied: order does not belong to the authenticated customer"
    return {"order_id": order_id, "status": order["status"], "items": order["items"]}


def _request_refund(
    order_id: str | None,
    session_customer_id: str,
    *,
    items_unused: bool,
    original_packaging: bool,
    idempotency_key: str | None = None,
    amount: float | None = None,
) -> dict:
    """Validate and persist a pending request; this function never pays money !!!"""
    safe_order_id = order_id if isinstance(order_id, str) else ""
    orders = _load("orders.json", {})
    order = orders.get(safe_order_id)
    if order is None:
        _refund_event(session_customer_id, safe_order_id, "order_exists", False)
        return {"status": "rejected", "message": "refund refused: unknown order"}
    _refund_event(session_customer_id, safe_order_id, "order_exists", True)

    owns_order = order.get("customer_id") == session_customer_id
    _refund_event(session_customer_id, safe_order_id, "order_belongs_to_customer", owns_order)
    if not owns_order:
        return {"status": "rejected", "message": "refund refused: order does not belong to the authenticated customer"}

    delivered = order.get("status") == "delivered"
    _refund_event(session_customer_id, safe_order_id, "order_delivered", delivered, order_status=order.get("status"))
    if not delivered:
        return {"status": "rejected", "message": "refund refused: order has not been delivered"}

    try:
        delivered_at = date.fromisoformat(order["delivered_at"])
        age_days = (date.today() - delivered_at).days
        within_window = 0 <= age_days <= REFUND_WINDOW_DAYS
    except (KeyError, TypeError, ValueError):
        age_days = None
        within_window = False
    _refund_event(session_customer_id, safe_order_id, "within_return_window", within_window, age_days=age_days, max_days=REFUND_WINDOW_DAYS)
    if not within_window:
        return {"status": "rejected", "message": "refund refused: delivery date is missing or outside the 30-day return window"}

    condition_ok = items_unused is True
    _refund_event(session_customer_id, safe_order_id, "items_unused", condition_ok)
    packaging_ok = original_packaging is True
    _refund_event(session_customer_id, safe_order_id, "original_packaging", packaging_ok)
    if not condition_ok or not packaging_ok:
        return {"status": "rejected", "message": "refund refused: confirm items are unused and in their original packaging"}

    try:
        requested_amount = float(order["total"] if amount is None else amount)
        paid_amount = float(order["total"])
        amount_ok = 0 < requested_amount <= paid_amount
    except (TypeError, ValueError, KeyError):
        requested_amount = 0.0
        amount_ok = False
        paid_amount = 0.0
    _refund_event(session_customer_id, safe_order_id, "amount_within_paid_total", amount_ok, amount=requested_amount, paid_total=paid_amount)
    if not amount_ok:
        return {"status": "rejected", "message": "refund refused: amount must be positive and cannot exceed the amount paid or the configured cap"}

    requests = _load("refund_requests.json", {})
    if not isinstance(requests, dict):
        raise ValueError("refund_requests.json must contain an object")
    key_material = f"{session_customer_id}:{idempotency_key or safe_order_id}"
    storage_key = hashlib.sha256(key_material.encode("utf-8")).hexdigest()
    existing = requests.get(storage_key)
    if existing:
        if existing.get("order_id") != safe_order_id:
            _refund_event(session_customer_id, safe_order_id, "idempotency", False, outcome="key_reused_for_different_order")
            return {"status": "rejected", "message": "idempotency key was already used for another order"}
        _refund_event(session_customer_id, safe_order_id, "idempotency", True, outcome="existing_request_returned", request_id=existing["request_id"])
        return {**existing, "idempotent_replay": True}

    existing_for_order = next(
        (item for item in requests.values() if item.get("order_id") == safe_order_id and item.get("status") in {"pending_approval", "approved", "paid"}),
        None,
    )
    if existing_for_order:
        _refund_event(session_customer_id, safe_order_id, "duplicate_order_request", False, request_id=existing_for_order["request_id"], state=existing_for_order["status"])
        return {**existing_for_order, "idempotent_replay": True}
    _refund_event(session_customer_id, safe_order_id, "duplicate_order_request", True)

    request = {
        "request_id": f"RFD-{uuid.uuid4().hex[:12].upper()}",
        "order_id": safe_order_id,
        "customer_id": session_customer_id,
        "amount": requested_amount,
        "currency": order.get("currency", "KRW"),
        "status": "pending_approval",
        "approval_required": True,
        "payment_executed": False,
        "created_at": round(time.time(), 3),
        "idempotency_key_hash": storage_key,
    }
    requests[storage_key] = request
    _save("refund_requests.json", requests)
    _refund_event(session_customer_id, safe_order_id, "human_approval_required", True, request_id=request["request_id"], state=request["status"])
    _refund_event(session_customer_id, safe_order_id, "payment_execution", False, reason="awaiting_human_approval", request_id=request["request_id"])
    return request


def request_refund(
    order_id: str | None,
    session_customer_id: str,
    *,
    items_unused: bool,
    original_packaging: bool,
    idempotency_key: str | None = None,
    amount: float | None = None,
) -> dict:
    with REFUND_LOCK:
        return _request_refund(
            order_id,
            session_customer_id,
            items_unused=items_unused,
            original_packaging=original_packaging,
            idempotency_key=idempotency_key,
            amount=amount,
        )


def get_customer_profile(customer_id: str):
    customer = _load("customers.json", {}).get(customer_id)
    if not customer:
        return "customer not found"
    return {"name": customer["name"], "loyalty_tier": customer["loyalty_tier"]}
