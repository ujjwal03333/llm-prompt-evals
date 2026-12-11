"""The four assertion checks. Each returns an AssertionResult and never raises."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass

from jsonschema import Draft202012Validator

from .providers import Provider, ProviderError
from .suite import Assertion

# A judge takes (criteria, output) and returns True if the output meets the criteria.
Judge = Callable[[str, str], bool]


@dataclass(frozen=True)
class AssertionResult:
    type: str
    status: str  # "pass", "fail" or "skip"
    detail: str


def make_llm_judge(provider: Provider) -> Judge:
    """Build a judge that asks `provider` to reply PASS or FAIL."""

    def judge(criteria: str, output: str) -> bool:
        reply = provider.complete(
            "You are grading an AI answer.\n"
            f"Criteria: {criteria}\n"
            f"Answer to grade:\n{output}\n\n"
            "Reply with PASS if the answer meets the criteria, otherwise FAIL. "
            "Put the word PASS or FAIL first, then one short reason."
        )
        verdict = reply.strip().upper()
        if verdict.startswith("PASS"):
            return True
        if verdict.startswith("FAIL"):
            return False
        raise ProviderError(f"judge reply did not start with PASS or FAIL: {reply[:60]!r}")

    return judge


def check(assertion: Assertion, output: str, judge: Judge | None = None) -> AssertionResult:
    """Run one assertion against a model output."""
    kind = assertion.type
    if kind == "contains":
        needle, hay = str(assertion.arg), output
        if assertion.ignore_case:
            needle, hay = needle.lower(), hay.lower()
        ok = needle in hay
        return AssertionResult(
            kind,
            "pass" if ok else "fail",
            f"text {'found' if ok else 'missing'}: {assertion.arg!r}",
        )

    if kind == "regex":
        flags = re.IGNORECASE if assertion.ignore_case else 0
        ok = re.search(str(assertion.arg), output, flags) is not None
        return AssertionResult(
            kind,
            "pass" if ok else "fail",
            f"pattern {'matched' if ok else 'did not match'}: {assertion.arg}",
        )

    if kind == "json_schema":
        try:
            parsed = json.loads(output)
        except json.JSONDecodeError as exc:
            return AssertionResult(kind, "fail", f"output is not valid JSON: {exc.msg}")
        errors = sorted(Draft202012Validator(assertion.arg).iter_errors(parsed), key=str)
        if errors:
            return AssertionResult(kind, "fail", f"schema violation: {errors[0].message}")
        return AssertionResult(kind, "pass", "valid JSON matching schema")

    if kind == "llm_judge":
        if judge is None:
            return AssertionResult(kind, "skip", "no judge available (use --provider openai)")
        try:
            ok = judge(str(assertion.arg), output)
        except ProviderError as exc:
            return AssertionResult(kind, "fail", f"judge error: {exc}")
        return AssertionResult(
            kind, "pass" if ok else "fail", f"judge said {'PASS' if ok else 'FAIL'}"
        )

    return AssertionResult(kind, "fail", f"unknown assertion type: {kind}")
