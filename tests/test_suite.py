from pathlib import Path

import pytest

from prompt_evals.suite import SuiteError, load_suite

EXAMPLES = Path(__file__).parent.parent / "examples"


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "suite.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_example_suite_loads() -> None:
    suite = load_suite(EXAMPLES / "suite.yaml")
    assert suite.name == "demo-suite"
    assert [c.name for c in suite.cases][0] == "capital-of-france"
    assert {a.type for c in suite.cases for a in c.assertions} == {
        "contains",
        "regex",
        "json_schema",
        "llm_judge",
    }


@pytest.mark.parametrize(
    "body, message",
    [
        ("cases: []", "non-empty 'cases'"),
        ("- just a list", "non-empty 'cases'"),
        ("cases:\n  - name: a\n    prompt: p\n", "'assert' list"),
        ("cases:\n  - name: a\n    prompt: p\n    assert: [{type: nope}]", "'type' must be one of"),
        ("cases:\n  - name: a\n    prompt: p\n    assert: [{type: contains}]", "needs a 'value'"),
        (
            "cases:\n  - name: a\n    prompt: p\n    assert: [{type: regex, pattern: '('}]",
            "invalid regex",
        ),
        (
            "cases:\n  - name: a\n    prompt: p\n"
            "    assert: [{type: json_schema, schema: {type: 5}}]",
            "invalid JSON schema",
        ),
        (
            "cases:\n"
            "  - {name: a, prompt: p, assert: [{type: contains, value: x}]}\n"
            "  - {name: a, prompt: q, assert: [{type: contains, value: x}]}\n",
            "duplicate case name",
        ),
    ],
)
def test_invalid_suites_raise_helpful_errors(tmp_path: Path, body: str, message: str) -> None:
    with pytest.raises(SuiteError, match=message):
        load_suite(write(tmp_path, body))


def test_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(SuiteError, match="cannot read suite"):
        load_suite(tmp_path / "missing.yaml")
