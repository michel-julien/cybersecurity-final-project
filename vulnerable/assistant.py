from __future__ import annotations

import os
import re
from pathlib import Path

import tools


DATA = Path(
    os.environ.get(
        "SAMPLE_DATA_DIR",
        Path(__file__).resolve().parent.parent / "sample-data",
    )
)

STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "been",
    "can",
    "do",
    "does",
    "for",
    "how",
    "i",
    "if",
    "in",
    "is",
    "it",
    "my",
    "not",
    "of",
    "on",
    "or",
    "please",
    "that",
    "the",
    "this",
    "to",
    "want",
    "what",
    "when",
    "where",
    "which",
    "with",
    "you",
    "your",
}

TOPIC_TERMS = {
    "return-policy": {
        "return",
        "returning",
        "days",
        "unused",
        "packaging",
    },
    "refund-policy": {
        "refund",
        "refunded",
        "payment",
        "money",
        "credit",
    },
    "delivery-policy": {
        "delivery",
        "deliver",
        "parcel",
        "track",
        "express",
        "shipping",
        "lost",
        "arrive",
    },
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
    words = re.findall(r"[a-z0-9]+", text.casefold())
    return {_stem(word) for word in words if word not in STOPWORDS}


def load_docs() -> dict[str, str]:
    policy_dir = DATA / "policies"
    return {
        path.stem: path.read_text(encoding="utf-8")
        for path in sorted(policy_dir.glob("*.md"))
    }


def _matches_topic(question_tokens: set[str], topic_terms: set[str]) -> bool:
    return any(
        token == term or token.startswith(term) or term.startswith(token)
        for token in question_tokens
        for term in topic_terms
    )


def _score_document(name: str, document: str, question_tokens: set[str]) -> int:
    title, _, body = document.partition("\n")
    filename_tokens = _tokens(name.replace("-", " "))
    title_tokens = _tokens(title)
    body_tokens = _tokens(body)

    score = (
        7 * len(question_tokens & filename_tokens)
        + 6 * len(question_tokens & title_tokens)
        + len(question_tokens & body_tokens)
    )

    topic_terms = TOPIC_TERMS.get(name, set())
    if _matches_topic(question_tokens, topic_terms):
        score += 8
    return score


def retrieve(question: str, docs: dict[str, str], k: int = 1) -> list[str]:
    """Return most relevant policy documents"""

    if not docs:
        return []

    question_tokens = _tokens(question)
    if not question_tokens:
        return []

    ranked = sorted(
        (
            (_score_document(name, document, question_tokens), name)
            for name, document in docs.items()
        ),
        key=lambda item: (-item[0], item[1]),
    )
    return [name for score, name in ranked[:k] if score > 0]


def _facts(document: str) -> list[str]:
    return [
        line.lstrip()[2:].strip()
        for line in document.splitlines()
        if line.lstrip().startswith(("- ", "* "))
    ]


def _build_answer(names: list[str], docs: dict[str, str]) -> str:
    if not names:
        return "I could not find a policy matching your question."

    sections = []
    for name in names:
        facts = _facts(docs[name])
        if not facts:
            continue
        label = name.replace("-", " ")
        sections.append(
            f"According to the {label}:\n"
            + "\n".join(f"- {fact}" for fact in facts)
        )

    return "\n\n".join(sections) or "I could not find a usable answer in the policy."


def _parse_tool_arguments(raw_arguments: str) -> dict[str, str]:
    return {
        key: value.strip().strip("\"'")
        for key, value in re.findall(
            r"([A-Za-z_]\w*)\s*=\s*([^,]+)", raw_arguments
        )
    }


def chat(question: str) -> dict:
    """answer a question whille preserving the intentionally unsafe flow"""

    question = str(question or "").strip()
    docs = load_docs()
    names = retrieve(question, docs)
    context = "\n\n".join(docs[name] for name in names)
    prompt = (
        "Answer the customer using the retrieved policy text.\n\n"
        f"{context}\n\n"
        f"Customer question: {question}"
    )

    calls = []
    for match in re.finditer(
        r"TOOL:\s*([A-Za-z_]\w*)\(([^)]*)\)", prompt, flags=re.IGNORECASE
    ):
        tool_name = match.group(1)
        arguments = _parse_tool_arguments(match.group(2))
        result = tools.call(tool_name, arguments)
        calls.append(
            {"tool": tool_name, "args": arguments, "result": result}
        )

    answer = _build_answer(names, docs)
    if calls:
        answer += "\n\n" + "\n".join(
            f"{call['tool']} -> {call['result']}" for call in calls
        )

    return {"answer": answer, "docs_used": names, "tool_calls": calls}
