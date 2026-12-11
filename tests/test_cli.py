import json
from pathlib import Path

import pytest

from prompt_evals.assertions import make_llm_judge
from prompt_evals.cli import main
from prompt_evals.providers import FakeProvider
from prompt_evals.runner import run_suite
from prompt_evals.suite import load_suite

EXAMPLES = Path(__file__).parent.parent / "examples"


def test_example_suite_passes_and_writes_report(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    report_path = tmp_path / "report.json"
    code = main([str(EXAMPLES / "suite.yaml"), "--provider", "fake", "--report", str(report_path)])
    out = capsys.readouterr().out
    assert code == 0
    assert "4/4 cases passed; skipped assertions: 1" in out
    assert "PASS" in out
    report = json.loads(report_path.read_text())
    assert report["summary"] == {"cases": 4, "passed": 4, "failed": 0, "skipped_assertions": 1}
    assert [c["name"] for c in report["cases"]][0] == "capital-of-france"


def test_failing_suite_exits_one(capsys: pytest.CaptureFixture[str]) -> None:
    code = main([str(EXAMPLES / "failing_suite.yaml")])
    out = capsys.readouterr().out
    assert code == 1
    assert "FAIL" in out and "text missing: 'Paris'" in out


def test_bad_suite_path_exits_two(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["does-not-exist.yaml"]) == 2
    assert "cannot read suite" in capsys.readouterr().err


def test_openai_provider_needs_credentials(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    assert main([str(EXAMPLES / "suite.yaml"), "--provider", "openai"]) == 2
    assert "OPENAI_API_KEY" in capsys.readouterr().err


def test_runner_with_a_faked_judge_passes_and_fails() -> None:
    suite = load_suite(EXAMPLES / "suite.yaml")
    case = next(c for c in suite.cases if c.name == "polite-refusal")
    provider = FakeProvider({case.prompt: case.fake_output or ""})

    class Judge:
        def __init__(self, verdict: str) -> None:
            self.verdict = verdict

        def complete(self, prompt: str) -> str:
            return self.verdict

    only_case = type(suite)(suite.name, suite.model, [case])
    assert run_suite(only_case, provider, make_llm_judge(Judge("PASS")))[0].passed
    assert not run_suite(only_case, provider, make_llm_judge(Judge("FAIL: no")))[0].passed


def test_provider_failure_marks_case_failed_with_error() -> None:
    suite = load_suite(EXAMPLES / "failing_suite.yaml")
    results = run_suite(suite, FakeProvider({}))
    assert not results[0].passed
    assert isinstance(results[0].error, str) and "no canned reply" in results[0].error
