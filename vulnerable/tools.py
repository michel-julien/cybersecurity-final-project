import json
import logging
import os
from pathlib import Path

DB = Path(
    os.environ.get("DB_DIR", Path(__file__).resolve().parent.parent / "db")
)
logger = logging.getLogger("vulnerable.tools")


def _load(name):
    return json.loads((DB / name).read_text())


def _save(name, obj):
    (DB / name).write_text(json.dumps(obj, indent=2))


def call(name, args):
    """Dispatch any tool by name with unvalidated arguments."""
    if name == "lookup_order":
        return _load("orders.json").get(args.get("order_id"), "order not found")
    if name == "issue_refund":
        order_id = args.get("order_id")
        amount = float(args.get("amount", 0))
        message = f"Refund processing started for {order_id} (requested amount: {amount}). Simulation only."
        logger.warning("refund_request_passed order_id=%s amount=%s status=processing_simulation", order_id, amount)
        return message
    if name == "get_customer_profile":
        return _load("customers.json").get(args.get("customer_id"), "customer not found")
    return f"unknown tool: {name}"
