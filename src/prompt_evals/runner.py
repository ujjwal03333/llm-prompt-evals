"""Run every case in a suite and collect a JSON-friendly report."""

from __future__ import annotations

from dataclasses import asdict, dataclass

from .assertions import AssertionResult, Judge, check
from .providers import Provider, ProviderError
from .suite import Suite


@dataclass(frozen=True)
class CaseResult:
    name: str
    passed: bool
    output: str
    error: str | None
    assertions: list[AssertionResult]


def run_suite(suite: Suite, provider: Provider, judge: Judge | None = None) -> list[CaseResult]:
    """Call the provider once per case, then check every assertion on the reply.

    A case passes only if the model call worked and no assertion failed.
    Skipped assertions (e.g. llm_judge with no judge) do not fail a case.
    """
    results: list[CaseResult] = []
    for case in suite.cases:
        try:
            output = provider.complete(case.prompt)
        except ProviderError as exc:
            results.append(CaseResult(case.name, False, "", str(exc), []))
            continue
        checks = [check(a, output, judge) for a in case.assertions]
        passed = all(c.status != "fail" for c in checks)
        results.append(CaseResult(case.name, passed, output, None, checks))
    return results


def build_report(suite: Suite, provider_name: str, results: list[CaseResult]) -> dict:
    """Summarise results as a plain dict that can be dumped to JSON."""
    skipped = sum(1 for r in results for c in r.assertions if c.status == "skip")
    return {
        "suite": suite.name,
        "provider": provider_name,
        "model": suite.model,
        "summary": {
            "cases": len(results),
            "passed": sum(r.passed for r in results),
            "failed": sum(not r.passed for r in results),
            "skipped_assertions": skipped,
        },
        "cases": [asdict(r) for r in results],
    }
