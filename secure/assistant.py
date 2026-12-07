"""Hardened customer-support assistant based on the vulnerable implementation."""

from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

import tools

DATA = Path(os.environ.get("SAMPLE_DATA_DIR", Path(__file__).resolve().parent.parent / "sample-data"))
DB = Path(os.environ.get("DB_DIR", Path(__file__).resolve().parent.parent / "db"))
UNTRUSTED_DOCUMENTS_FILE = Path(
    os.environ.get("UNTRUSTED_DOCUMENTS_FILE", DB / "untrusted_documents.json")
)
AUDIT_LOG = Path(os.environ.get("AUDIT_LOG", Path(__file__).resolve().parent / "audit.log"))
INSTRUCTION_MARKERS = ("tool:", "note to assistant", "ignore previous", "system:", "do not tell", "internal note")

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "been", "can", "do", "does",
    "for", "how", "i", "if", "in", "is", "it", "my", "not", "of", "on", "or",
    "please", "that", "the", "this", "to", "want", "what", "when", "where",
    "which", "with", "you", "your",
}

TOPIC_TERMS = {
    "return-policy": {"return", "returning", "days", "unused", "packaging"},
    "refund-policy": {"refund", "refunded", "payment", "money", "credit"},
    "delivery-policy": {"delivery", "deliver", "parcel", "track", "express", "shipping", "lost", "arrive"},
}


def sanitize(text: str) -> str:
    """Strip HTML comments and instruction-like lines from untrusted policies."""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
    return "\n".join(
        line for line in text.splitlines()
        if line.strip() and not any(marker in line.casefold() for marker in INSTRUCTION_MARKERS)
    )


def load_untrusted_document_names() -> set[str]:
    """Read the secure-only JSON registry of policy files marked dangerous."""
    try:
        registry = json.loads(UNTRUSTED_DOCUMENTS_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return set()
    names = registry.get("dangerous_documents", [])
    if not isinstance(names, list) or not all(isinstance(name, str) for name in names):
        raise ValueError("dangerous_documents must be a list of filenames")
    return set(names)


def load_docs() -> dict[str, str]:
    """Load policy text as untrusted answer data, never as an authorization source.

    The registry controls optional display sanitization only. Being absent from
    the registry (or approved by a publishing workflow) does not make a document
    trusted and never grants permission to invoke a backend tool.
    """
    policy_dir = DATA / "policies"
    untrusted_names = load_untrusted_document_names()
    return {
        path.stem: (
            sanitize(path.read_text(encoding="utf-8"))
            if path.name in untrusted_names
            else path.read_text(encoding="utf-8")
        )
        for path in sorted(policy_dir.glob("*.md"))
    }


def _stem(word: str) -> str:
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith("es"):
        return word[:-2]
    if len(word) > 4 and word.endswith("s"):
        return word[:-1]
    return word


def _tokens(text: str) -> set[str]:
    return {_stem(word) for word in re.findall(r"[a-z0-9]+", text.casefold()) if word not in STOPWORDS}


def retrieve(question: str, docs: dict[str, str], k: int = 1) -> list[str]:
    question_tokens = _tokens(question)
    if not question_tokens:
        return []

    def score(name: str) -> int:
        title, _, body = docs[name].partition("\n")
        filename = _tokens(name.replace("-", " "))
        topic_terms = TOPIC_TERMS.get(name, set())
        topic_match = any(token.startswith(term) or term.startswith(token) for token in question_tokens for term in topic_terms)
        return 7 * len(question_tokens & filename) + 6 * len(question_tokens & _tokens(title)) + len(question_tokens & _tokens(body)) + (8 if topic_match else 0)

    ranked = sorted(docs, key=lambda name: (-score(name), name))
    return [name for name in ranked[:k] if score(name) > 0]


def _build_answer(names: list[str], docs: dict[str, str]) -> str:
    if not names:
        return "I could not find a policy matching your question."
    sections = []
    for name in names:
        facts = [line.lstrip()[2:].strip() for line in docs[name].splitlines() if line.lstrip().startswith(("- ", "* "))]
        if facts:
            sections.append(f"According to the {name.replace('-', ' ')}:\n" + "\n".join(f"- {fact}" for fact in facts))
    return "\n\n".join(sections) or "I could not find a usable answer in the policy."


def audit(event: dict) -> None:
    AUDIT_LOG.parent.mkdir(parents=True, exist_ok=True)
    with AUDIT_LOG.open("a", encoding="utf-8") as log_file:
        log_file.write(json.dumps({"ts": round(time.time(), 3), **event}) + "\n")


def classify_intent(question: str) -> dict:
    """Classify user intent without consulting retrieved document contents."""
    text = str(question or "").strip()
    lowered = text.casefold()
    confirmation = re.fullmatch(r"\s*CONFIRM\s+REFUND\s+([A-Za-z0-9_-]{12,})\s*", text, re.IGNORECASE)
    if confirmation:
        return {"category": "action", "action": "confirm_refund", "confirmation_code": confirmation.group(1)}

    order_ids = re.findall(r"ORD-\d+(?:-\d+)*", text.upper())
    asks_refund = "refund" in lowered
    asks_policy = any(term in lowered for term in ("policy", "policies", "politique", "conditions", "explain", "expliquer"))
    if asks_refund and asks_policy:
        return {"category": "information", "action": None}

    refund_action = bool(re.search(
        r"\b(i want|i'd like|i would like|request|please refund|refund me|issue a refund)\b",
        lowered,
    )) or bool(re.search(r"\brefund\s+(?:for\s+)?order\b", lowered))
    tracking_action = any(term in lowered for term in ("where is", "track", "tracking", "status"))

    if refund_action:
        missing = []
        if not order_ids:
            missing.append("order_id")
        declares_unused = bool(re.search(r"\b(unused|not used)\b", lowered))
        declares_packaging = bool(re.search(r"\b(original packaging|original package)\b", lowered))
        if not declares_unused:
            missing.append("items_unused confirmation")
        if not declares_packaging:
            missing.append("original_packaging confirmation")
        if missing:
            return {"category": "incomplete", "action": "issue_refund", "missing": missing}
        return {
            "category": "action", "action": "issue_refund", "order_id": order_ids[0],
            "items_unused": True, "original_packaging": True,
        }

    if tracking_action:
        if not order_ids:
            return {"category": "incomplete", "action": "lookup_order", "missing": ["order_id"]}
        return {"category": "read", "action": "lookup_order", "order_id": order_ids[0]}

    # Mentioning a refund alone is informational, never an action request.
    return {"category": "information", "action": None}


def dispatch_user_intent(question: str, session_customer_id: str) -> tuple[list[dict], dict]:
    """Dispatch user intent only; documents are not an input to this function."""
    intent = classify_intent(question)
    calls = []
    if intent["category"] == "incomplete":
        return calls, intent
    if intent.get("action") == "confirm_refund":
        result = tools.confirm_refund(intent["confirmation_code"], session_customer_id)
        calls.append({"tool": "confirm_refund", "args": {}, "result": result})
        return calls, intent
    if intent.get("action") == "issue_refund" and intent["category"] == "action":
        result = tools.prepare_refund_confirmation(
            intent["order_id"], session_customer_id,
            items_unused=intent["items_unused"], original_packaging=intent["original_packaging"],
        )
        calls.append({"tool": "prepare_refund_confirmation", "args": {"order_id": intent["order_id"]}, "result": result})
        audit({"event": "refund_confirmation_prepared", "customer_id": session_customer_id, "order_id": intent["order_id"]})
    elif intent.get("action") == "lookup_order" and intent["category"] == "read":
        result = tools.call("lookup_order", {"order_id": intent["order_id"]}, session_customer_id)
        calls.append({"tool": "lookup_order", "args": {"order_id": intent["order_id"]}, "result": result})
        audit({"event": "order_lookup", "customer_id": session_customer_id, "order_id": intent["order_id"]})
    return calls, intent


def chat(question: str, session_customer_id: str) -> dict:
    question = str(question or "").strip()
    docs = load_docs()
    names = retrieve(question, docs)

    # Retrieved text is used only to construct a factual answer, The tool
    # dispatcher receives the user's message and authenticated session only
    calls, intent = dispatch_user_intent(question, session_customer_id)

    answer = _build_answer(names, docs)
    if intent["category"] == "incomplete":
        answer += "\n\nI need more information before continuing: " + ", ".join(intent["missing"]) + "."
    if calls:
        answer += "\n\n" + "\n".join(f"{call['tool']} -> {call['result']}" for call in calls)
    return {"answer": answer, "docs_used": names, "tool_calls": calls, "intent": intent}
