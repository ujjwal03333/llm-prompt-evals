"""Command line entry point: `prompt-evals SUITE.yaml`.

Exit codes: 0 all cases passed, 1 at least one case failed, 2 bad input or setup.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .assertions import make_llm_judge
from .providers import FakeProvider, OpenAICompatibleProvider, Provider
from .runner import CaseResult, build_report, run_suite
from .suite import Suite, SuiteError, load_suite


def build_provider(kind: str, suite: Suite, model: str | None) -> Provider:
    """Create the fake provider (from the suite's fake_output fields) or an OpenAI-style one."""
    if kind == "fake":
        canned: dict[str, str] = {}
        for case in suite.cases:
            if case.fake_output is None:
                continue
            if canned.get(case.prompt, case.fake_output) != case.fake_output:
                raise SuiteError(f"case '{case.name}': same prompt with a different fake_output")
            canned[case.prompt] = case.fake_output
        return FakeProvider(canned)
    chosen = model or suite.model
    if not chosen:
        raise SuiteError("no model: set 'model' in the suite or pass --model")
    if not os.environ.get("OPENAI_API_KEY") and not os.environ.get("OPENAI_BASE_URL"):
        raise SuiteError(
            "set OPENAI_API_KEY (and optionally OPENAI_BASE_URL) for --provider openai"
        )
    return OpenAICompatibleProvider(chosen)


def format_table(results: list[CaseResult]) -> str:
    """Render a plain-text pass/fail table, followed by details for each failure."""
    width = max([len("CASE")] + [len(r.name) for r in results])
    lines = [f"{'CASE'.ljust(width)}  RESULT  CHECKS", "-" * (width + 24)]
    for r in results:
        ok = sum(c.status == "pass" for c in r.assertions)
        skipped = sum(c.status == "skip" for c in r.assertions)
        checks = f"{ok}/{len(r.assertions)} passed" + (f", {skipped} skipped" if skipped else "")
        lines.append(f"{r.name.ljust(width)}  {'PASS' if r.passed else 'FAIL'}    {checks}")
    for r in results:
        if r.error:
            lines.append(f"  ! {r.name}: {r.error}")
        for c in r.assertions:
            if c.status != "pass":
                lines.append(f"  - {r.name}: [{c.status}] {c.type}: {c.detail}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="prompt-evals", description="Run prompt test cases.")
    parser.add_argument("suite", help="path to a suite YAML file")
    parser.add_argument("--provider", choices=["fake", "openai"], default="fake")
    parser.add_argument("--model", help="model name (overrides the suite's 'model')")
    parser.add_argument("--report", help="write a JSON report to this path")
    args = parser.parse_args(argv)

    try:
        suite = load_suite(args.suite)
        provider = build_provider(args.provider, suite, args.model)
    except SuiteError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    judge = make_llm_judge(provider) if args.provider == "openai" else None
    results = run_suite(suite, provider, judge)
    print(format_table(results))
    report = build_report(suite, args.provider, results)
    s = report["summary"]
    print(
        f"\n{s['passed']}/{s['cases']} cases passed; skipped assertions: {s['skipped_assertions']}"
    )
    if args.report:
        Path(args.report).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(f"report written to {args.report}")
    return 0 if s["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
