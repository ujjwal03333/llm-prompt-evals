import pytest

from prompt_evals.assertions import check, make_llm_judge
from prompt_evals.providers import FakeProvider, ProviderError
from prompt_evals.suite import Assertion

SCHEMA = {"type": "object", "required": ["n"], "properties": {"n": {"type": "integer"}}}


def test_contains_is_case_sensitive_by_default() -> None:
    assert check(Assertion("contains", "Paris"), "I like Paris").status == "pass"
    assert check(Assertion("contains", "paris"), "I like Paris").status == "fail"
    assert check(Assertion("contains", "paris", ignore_case=True), "I like Paris").status == "pass"


def test_regex_uses_search() -> None:
    assert check(Assertion("regex", r"ORD-\d{5}"), "id: ORD-12345!").status == "pass"
    assert check(Assertion("regex", r"ORD-\d{5}"), "id: ORD-12").status == "fail"


@pytest.mark.parametrize(
    "output, status, fragment",
    [
        ('{"n": 3}', "pass", "valid JSON"),
        ("not json", "fail", "not valid JSON"),
        ('{"n": "three"}', "fail", "schema violation"),
        ("{}", "fail", "schema violation"),
    ],
)
def test_json_schema(output: str, status: str, fragment: str) -> None:
    result = check(Assertion("json_schema", SCHEMA), output)
    assert result.status == status
    assert fragment in result.detail


def test_llm_judge_is_skipped_without_a_judge() -> None:
    assert check(Assertion("llm_judge", "be polite"), "hi").status == "skip"


def test_llm_judge_uses_the_judge_verdict() -> None:
    seen: list[tuple[str, str]] = []

    def fake_judge(criteria: str, output: str) -> bool:
        seen.append((criteria, output))
        return output == "good"

    assert check(Assertion("llm_judge", "be nice"), "good", fake_judge).status == "pass"
    assert check(Assertion("llm_judge", "be nice"), "bad", fake_judge).status == "fail"
    assert seen[0] == ("be nice", "good")


class ReplyProvider:
    """Test double: returns the same reply to any prompt and remembers the last prompt."""

    def __init__(self, reply: str) -> None:
        self.reply = reply
        self.last_prompt = ""

    def complete(self, prompt: str) -> str:
        self.last_prompt = prompt
        return self.reply


@pytest.mark.parametrize(
    "reply, expected", [("PASS - good", True), ("fail: rude", False), (" pass", True)]
)
def test_make_llm_judge_parses_verdicts(reply: str, expected: bool) -> None:
    provider = ReplyProvider(reply)
    assert make_llm_judge(provider)("be polite", "hello") is expected
    assert "be polite" in provider.last_prompt and "hello" in provider.last_prompt


def test_unparseable_judge_reply_is_a_failed_assertion() -> None:
    judge = make_llm_judge(ReplyProvider("maybe?"))
    result = check(Assertion("llm_judge", "be polite"), "hello", judge)
    assert result.status == "fail"
    assert "judge error" in result.detail


def test_fake_provider_without_canned_reply_raises() -> None:
    with pytest.raises(ProviderError):
        FakeProvider({}).complete("anything")
