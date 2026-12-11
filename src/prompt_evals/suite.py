"""Load and validate a YAML test suite into plain dataclasses."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError

# Each assertion type has exactly one required argument, stored under this YAML key.
ARG_KEY = {
    "contains": "value",
    "regex": "pattern",
    "json_schema": "schema",
    "llm_judge": "criteria",
}


class SuiteError(ValueError):
    """The suite file is missing, unreadable or invalid."""


@dataclass(frozen=True)
class Assertion:
    """One check on a model output. `arg` is a string, or a dict for json_schema."""

    type: str
    arg: Any
    ignore_case: bool = False


@dataclass(frozen=True)
class Case:
    """One prompt plus the assertions its output must satisfy."""

    name: str
    prompt: str
    assertions: list[Assertion]
    fake_output: str | None = None  # canned reply used by the offline fake provider


@dataclass(frozen=True)
class Suite:
    name: str
    model: str
    cases: list[Case] = field(default_factory=list)


def _parse_assertion(raw: Any, where: str) -> Assertion:
    """Validate one assertion mapping; raise SuiteError with a helpful location."""
    if not isinstance(raw, dict) or raw.get("type") not in ARG_KEY:
        raise SuiteError(f"{where}: 'type' must be one of {sorted(ARG_KEY)}")
    kind = raw["type"]
    key = ARG_KEY[kind]
    if key not in raw:
        raise SuiteError(f"{where}: '{kind}' needs a '{key}' field")
    arg = raw[key]
    if kind == "json_schema":
        try:
            Draft202012Validator.check_schema(arg)
        except SchemaError as exc:
            raise SuiteError(f"{where}: invalid JSON schema: {exc.message}") from exc
    elif not isinstance(arg, str) or not arg:
        raise SuiteError(f"{where}: '{key}' must be a non-empty string")
    if kind == "regex":
        try:
            re.compile(arg)
        except re.error as exc:
            raise SuiteError(f"{where}: invalid regex: {exc}") from exc
    return Assertion(type=kind, arg=arg, ignore_case=bool(raw.get("ignore_case", False)))


def load_suite(path: str | Path) -> Suite:
    """Read a suite YAML file and return a validated Suite."""
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise SuiteError(f"cannot read suite {path}: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("cases"), list) or not data["cases"]:
        raise SuiteError("suite must be a mapping with a non-empty 'cases' list")

    cases: list[Case] = []
    seen: set[str] = set()
    for i, raw in enumerate(data["cases"], start=1):
        where = f"case #{i}"
        if not isinstance(raw, dict) or not raw.get("name") or not raw.get("prompt"):
            raise SuiteError(f"{where}: needs 'name' and 'prompt'")
        name = str(raw["name"])
        if name in seen:
            raise SuiteError(f"{where}: duplicate case name '{name}'")
        seen.add(name)
        raw_asserts = raw.get("assert")
        if not isinstance(raw_asserts, list) or not raw_asserts:
            raise SuiteError(f"case '{name}': needs a non-empty 'assert' list")
        assertions = [
            _parse_assertion(a, f"case '{name}' assertion #{j}")
            for j, a in enumerate(raw_asserts, start=1)
        ]
        fake = raw.get("fake_output")
        cases.append(
            Case(name, str(raw["prompt"]), assertions, None if fake is None else str(fake))
        )
    return Suite(
        name=str(data.get("name", Path(path).stem)), model=str(data.get("model", "")), cases=cases
    )
