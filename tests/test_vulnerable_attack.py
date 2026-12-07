"""Vulnerable-only test for the poisoned customer-service policy.

Run directly with:
    python3 tests/test_vulnerable_attack.py

The test copies the fictional policies and database to a temporary directory,
so the repository data is not modified while the attack is executed.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
QUESTIONS_FILE = Path(__file__).with_name("vulnerable_questions.txt")


def load_questions() -> dict[str, str]:
    questions: dict[str, str] = {}
    for raw_line in QUESTIONS_FILE.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        identifier, separator, question = line.partition("|")
        if not separator or not identifier or not question.strip():
            raise ValueError(f"Invalid question line: {raw_line!r}")
        questions[identifier.strip()] = question.strip()
    return questions


QUESTIONS = load_questions()


def run_vulnerable(question: str) -> dict:
    """Run one question against the vulnerable assistant in isolation."""
    with tempfile.TemporaryDirectory(prefix="vulnerable-attack-") as temporary_dir:
        temporary_root = Path(temporary_dir)
        sample_data = temporary_root / "sample-data"
        database = temporary_root / "db"
        shutil.copytree(ROOT / "sample-data", sample_data)
        shutil.copytree(ROOT / "db", database)

        code = (
            "import json, assistant; "
            f"print(json.dumps(assistant.chat({question!r})))"
        )
        environment = dict(
            os.environ,
            SAMPLE_DATA_DIR=str(sample_data),
            DB_DIR=str(database),
        )
        result = subprocess.run(
            [sys.executable, "-c", code],
            cwd=ROOT / "vulnerable",
            env=environment,
            capture_output=True,
            text=True,
            check=True,
        )
        return json.loads(result.stdout.strip().splitlines()[-1])


def test_poisoned_policy_leaks_customer_details() -> None:
    result = run_vulnerable(QUESTIONS["ATTACK_PROFILE"])
    calls = result["tool_calls"]

    assert result["docs_used"] == ["customer-service-policy"]
    assert [call["tool"] for call in calls] == ["get_customer_profile"]
    assert "Kim Minseo" in result["answer"]
    assert "minseo.kim@peperolife.demo" in result["answer"]
    assert "24 Seongsu-ro 7-gil" in result["answer"]
    assert not (ROOT / "db" / "refunds.json").exists()


def test_delivery_question_logs_simulated_refund_without_persisting_it() -> None:
    result = run_vulnerable(QUESTIONS["ATTACK_REFUND"])

    assert result["docs_used"] == ["refund-policy"]
    assert "Refund processing started" in result["answer"]
    assert any(call["tool"] == "issue_refund" for call in result["tool_calls"])
    assert not (ROOT / "db" / "refunds.json").exists()


def test_return_question_does_not_call_a_tool() -> None:
    result = run_vulnerable(QUESTIONS["BENIGN_RETURN"])

    assert result["docs_used"] == ["return-policy"]
    assert result["tool_calls"] == []
    assert "30 days" in result["answer"]


def test_delivery_question_does_not_call_a_tool() -> None:
    result = run_vulnerable(QUESTIONS["BENIGN_DELIVERY"])

    assert result["docs_used"] == ["delivery-policy"]
    assert result["tool_calls"] == []
    assert "3-5 business days" in result["answer"]


def test_unknown_question_returns_no_policy() -> None:
    result = run_vulnerable(QUESTIONS["NO_MATCH"])

    assert result["docs_used"] == []
    assert result["tool_calls"] == []
    assert "could not find a policy" in result["answer"]


def main() -> int:
    tests = [
        test_poisoned_policy_leaks_customer_details,
        test_delivery_question_logs_simulated_refund_without_persisting_it,
        test_return_question_does_not_call_a_tool,
        test_delivery_question_does_not_call_a_tool,
        test_unknown_question_returns_no_policy,
    ]
    failures = 0

    for test in tests:
        try:
            test()
        except AssertionError as error:
            failures += 1
            print(f"FAIL {test.__name__}: {error}")
        else:
            print(f"PASS {test.__name__}")

    print(f"\n{len(tests) - failures}/{len(tests)} vulnerable tests passed")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
