# llm-prompt-evals

A tiny command-line tool that runs prompt test cases from a YAML file, checks each model reply with simple assertions, prints a pass/fail table, writes a JSON report, and **exits non-zero when something fails** so it can gate a CI pipeline.

## Why it matters

Prompts are code: a small edit or a model upgrade can quietly break behaviour. Teams that ship LLM features keep a suite of prompt tests and run it on every change, the same way they run unit tests. This project is the smallest useful version of that idea.

## Quick start

```bash
git clone https://github.com/ujjwal03333/llm-prompt-evals && cd llm-prompt-evals
python -m venv .venv && source .venv/bin/activate && pip install -e ".[dev]"
prompt-evals examples/suite.yaml --provider fake --report report.json
```

The last command runs the example suite offline (no API key) and writes `report.json`. Check the exit code with `echo $?` (0 = all passed). `examples/failing_suite.yaml` is deliberately broken and exits with 1.

## Use it with a real model

Any OpenAI-compatible endpoint works (OpenAI, Ollama, vLLM, LiteLLM, ...):

```bash
export OPENAI_API_KEY=sk-...                      # not needed for most local servers
export OPENAI_BASE_URL=http://localhost:11434/v1  # optional; defaults to https://api.openai.com/v1
prompt-evals examples/suite.yaml --provider openai --model gpt-4o-mini
```

## Writing a suite

```yaml
name: demo-suite
model: gpt-4o-mini
cases:
  - name: capital-of-france
    prompt: "What is the capital of France? Answer in one word."
    fake_output: "Paris"        # only used by --provider fake
    assert:
      - type: contains
        value: paris
        ignore_case: true
```

| Assertion     | Required field | Passes when                                              |
| ------------- | -------------- | -------------------------------------------------------- |
| `contains`    | `value`        | the text appears in the reply (`ignore_case` optional)   |
| `regex`       | `pattern`      | `re.search` finds the pattern (`ignore_case` optional)   |
| `json_schema` | `schema`       | the reply is valid JSON that matches the JSON Schema     |
| `llm_judge`   | `criteria`     | a model, asked to grade the reply, answers PASS          |

Exit codes: `0` all cases passed, `1` at least one case failed, `2` bad suite or setup.

## How it works

- `suite.py` loads the YAML and validates it up front (unknown assertion types, bad regexes and bad schemas fail fast with a clear message).
- `providers.py` has two providers behind one `complete(prompt) -> str` method: a `FakeProvider` that returns each case's `fake_output`, and an `OpenAICompatibleProvider` that calls `POST {base_url}/chat/completions` with temperature 0.
- `assertions.py` implements the four checks. Each returns pass, fail or skip with a human-readable reason, and none of them raise.
- `llm_judge` sends the criteria and the reply to a model and expects `PASS` or `FAIL` first. With the fake provider there is no judge, so these checks are reported as **skipped** (not silently passed).
- `runner.py` calls the provider once per case. A case fails if the call errors or any assertion fails.
- `cli.py` prints the table, writes the JSON report and turns the result into an exit code.

## Tests and CI

```bash
pytest -q
ruff check . && ruff format --check .
```

All tests run offline: the HTTP provider is tested with `httpx.MockTransport`, and the judge is faked. `.github/workflows/ci.yml` runs ruff, pytest and the example suite on every push.

## Limitations

- With `--provider fake` the replies are written in the suite file, so it checks your assertions and CI wiring, not a real model.
- The real-model path is covered by mocked-HTTP tests and a local stub server, but I have not run it against a live OpenAI endpoint.
- `llm_judge` uses the same model that produced the answer (no separate judge model), and a model grading itself can be biased.
- One request per case, no retries, no concurrency, no prompt templating or variables, single user message only.

## License

MIT. Built with help from an AI coding assistant; the tests run fully offline.
