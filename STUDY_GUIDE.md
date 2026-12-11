# Study guide

Plain-English notes so I can explain every part of this project in an interview. Read the code next to this file.

## The big picture

You give the tool a YAML file of test cases. For each case it sends the prompt to a model, then runs a few checks on the reply. If any check fails, the program exits with code 1, so a CI pipeline goes red. It is "unit tests for prompts".

## File by file

**`src/prompt_evals/suite.py`**: reads the YAML and turns it into three small dataclasses: `Suite` (name, model, cases), `Case` (name, prompt, assertions, optional `fake_output`) and `Assertion` (type, one argument, optional `ignore_case`). `ARG_KEY` says which YAML field each assertion type needs (`contains` needs `value`, `regex` needs `pattern`, and so on). `load_suite` checks everything up front: unknown types, empty fields, duplicate case names, regexes that don't compile and JSON schemas that aren't valid. Any problem raises `SuiteError` with a message that says where.

**`src/prompt_evals/providers.py`**: a "provider" is anything with `complete(prompt) -> str`. `FakeProvider` looks the prompt up in a dictionary of canned replies. `OpenAICompatibleProvider` posts to `{base_url}/chat/completions` with `temperature: 0` and returns `choices[0].message.content`. Network, HTTP-status and odd-response problems are all turned into one `ProviderError`, so callers have one thing to catch.

**`src/prompt_evals/assertions.py`**: `check(assertion, output, judge)` runs one check and returns an `AssertionResult` with status `pass`, `fail` or `skip` and a readable reason. It never raises. `contains` is a substring test, `regex` uses `re.search`, `json_schema` does `json.loads` then validates with the `jsonschema` library, and `llm_judge` calls a judge function. `make_llm_judge(provider)` builds that function: it asks the model to answer PASS or FAIL and treats any other reply as an error (a failed assertion, not a pass).

**`src/prompt_evals/runner.py`**: loops over the cases, calls the provider once per case, runs each assertion, and marks the case passed only if the call worked and nothing failed. `build_report` turns the results into a plain dict for the JSON file.

**`src/prompt_evals/cli.py`**: parses arguments, builds the provider (fake or OpenAI-compatible), prints the table, writes the report, and returns the exit code (0, 1 or 2).

**`examples/suite.yaml`** is a passing demo suite. **`examples/failing_suite.yaml`** is broken on purpose to show exit code 1.

**`tests/`**: `test_suite.py` (loading and error messages), `test_assertions.py` (each check, plus the judge with fakes), `test_providers.py` (HTTP provider with a mocked transport) and `test_cli.py` (exit codes, report file, runner with a faked judge). Nothing touches the network.

## Likely interview questions

**1. Why test prompts at all?**
A prompt or model change can silently change behaviour, like a format that downstream code depends on. A suite of cases run on every change catches that early, the same way unit tests catch code regressions.

**2. Why four assertion types? When would you use each?**
`contains` and `regex` are cheap, deterministic checks for required facts or formats (an order id). `json_schema` is for structured output that code will parse. `llm_judge` is for qualities you can't pattern-match, like "politely declines". I prefer deterministic checks first and the judge only where nothing else works.

**3. What are the risks of LLM-as-judge?**
It costs money, it can be wrong or inconsistent, and a model can favour its own style. In this code the judge is the same model as the one being tested, which is a known weakness (listed in the README). The judge must start its reply with PASS or FAIL; anything else counts as a failed assertion so it can't pass by accident.

**4. How do the tests run without a model? What does that prove?**
The HTTP provider is tested with `httpx.MockTransport`, and the judge is replaced by a fake. That proves the plumbing: request shape, parsing, assertions, exit codes. It does not prove anything about a real model's quality, and I haven't run it against a live OpenAI endpoint.

**5. Why do exit codes matter?**
CI decides pass or fail from the process exit code. Here 0 means all cases passed, 1 means a case failed, and 2 means the setup was wrong (bad YAML, missing key). Keeping 1 and 2 separate tells you "the prompt regressed" apart from "the test is misconfigured".

**6. Why `temperature: 0`? Does that make the output deterministic?**
It makes the output as repeatable as the API allows, which is what you want in tests. It is not a guarantee: providers can still vary slightly between runs or model versions.

**7. Model outputs are non-deterministic. How would you handle flaky cases?**
Not implemented here. Options: run each case several times and require a pass rate, loosen exact checks into regexes or judge criteria, and pin the model version. I would add a `runs` and `min_pass_rate` field per case.

**8. How would you add a new assertion type or a new provider?**
For an assertion, add a name and argument key to `ARG_KEY` in `suite.py` and a branch in `check()` in `assertions.py`, plus tests. For a provider, write a class with `complete(prompt) -> str` and raise `ProviderError` on failure; the runner doesn't need to change because it only depends on that one method.
