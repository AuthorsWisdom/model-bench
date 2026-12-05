# model-bench

model-bench runs the same small coding tasks against more than one LLM and
writes down who passed. It is a local harness: one task folder, one provider
interface, one sandbox, one report.

Pass rates in a report describe that run only. This repository does not
publish benchmark scores.

Written by [Christopher Espinoza](https://github.com/AuthorsWisdom),
Seven Swords Productions.

## Install

Python 3.11 or newer.

```bash
python -m pip install -e ".[dev]"
```

The install has no runtime dependencies. pytest is the development extra,
and it is also what the shipped tasks run.

## Keys

Providers read keys only from the environment. A provider with no key is
skipped. Nothing in this repo stores a key.

| Provider | Environment variable |
| --- | --- |
| xAI Grok | `XAI_API_KEY` |
| Anthropic Claude | `ANTHROPIC_API_KEY` |
| OpenAI | `OPENAI_API_KEY` |

```bash
export XAI_API_KEY=your-key
export ANTHROPIC_API_KEY=your-key
export OPENAI_API_KEY=your-key
```

The offline `fake` provider does not use a key. It returns the `solution/`
files checked into a task, which is how the test suite runs without network
access.

## Usage

List tasks:

```bash
model-bench tasks
```

Run every model in [`model-bench.toml`](model-bench.toml) whose key is set.
Grok is the first entry. Reports are written to `results/`.

```bash
model-bench run
```

Run one model, one task, with one repair attempt:

```bash
model-bench run --provider xai --model grok-4.7 --task gb-2bpp-tile --repairs 1 --output results
```

Try the harness with no API key:

```bash
model-bench run --provider fake --model fake --output results
```

`--output` writes three files:

- `report.md`
- `report.json`
- `report.html`

Each one starts with a line that the file is a single local run, not a
leaderboard. `results/` is gitignored.

A run exits 0 when at least one provider ran, including when some tasks
fail. It exits 2 when the config or the task list is unusable, or when
every configured provider was skipped.

## What a run does

For each model and each task:

1. Copy `starter/` into a fresh temp directory.
2. Ask the model for a JSON file set, or a unified diff.
3. Write those files only inside that directory. A path that escapes it is
   rejected. The model's text is not executed on its own.
4. Copy `tests/` on top, so a model cannot replace the tests.
5. Run the test command with that directory as its working directory, and
   with provider API keys removed from the environment.
6. If the tests fail and repairs remain, send the test output back and try
   again from a clean starter tree.

`python` and `python3` in a test command run under the interpreter that
launched model-bench, so a task file can say `python` on machines where the
binary is named `python3`.

The default test command is `python -m pytest -q tests`. Override it with
`test_command` in `task.toml`. The default per-task timeout is 30 seconds.

## Models

[`model-bench.toml`](model-bench.toml) is the model list. The client sends
the `model` string unchanged. Names below are the ones in the sample file,
taken from each vendor's docs on 2026-12-05. Check the docs before you
change them; vendors retire ids.

| Provider | Sample model | Endpoint | Docs |
| --- | --- | --- | --- |
| xAI | `grok-4.7` | `POST https://api.x.ai/v1/responses` | [Models](https://docs.x.ai/developers/models), [Responses](https://docs.x.ai/developers/rest-api-reference/inference/responses) |
| Anthropic | `claude-sonnet-5-5` | `POST https://api.anthropic.com/v1/messages` | [Models](https://platform.claude.com/docs/en/models/overview), [Messages](https://platform.claude.com/docs/en/api/http/messages) |
| OpenAI | `gpt-6.2-sol` | `POST https://api.openai.com/v1/responses` | [Model selection](https://developers.openai.com/api/docs/guides/model-selection), [Responses](https://developers.openai.com/api/docs/api-reference/responses/create) |

xAI calls use `search_parameters.mode = "off"` and `store = false`.
Anthropic calls send `anthropic-version: 2026-10-21` and do not send
temperature. OpenAI calls put the standing instructions in a `developer`
message, set `store` false, and send no tools.

Optional `input_usd_per_million` and `output_usd_per_million` are
short-context list prices used only when the API returns token counts and
does not return a dollar cost. The sample rates are the public prices from
those docs for a short prompt. A long prompt costs more than the estimate.
xAI's `cost_in_usd_ticks` (10 billion ticks per dollar), when present, is
recorded as the API cost instead of the estimate. The report labels the
source `api` or `estimate`.

## Tasks

Eight tasks ship in [`tasks/`](tasks/). Two of them are small retro graphics
routines: a Game Boy 2bpp tile encoder (`gb-2bpp-tile`) and a nearest-color
palette quantizer (`palette-quantize`). `sprite-rle` packs a sprite buffer
as count/value pairs. The others are short string and data functions.

A task is a directory:

```text
tasks/gb-2bpp-tile/
  task.toml     # id, title, timeout, optional test_command
  prompt.md     # shown to the model
  starter/      # copied into the sandbox first
  tests/        # copied in after the model writes
  solution/     # used only by the fake provider; never shown to a model
```

`task.toml` for a task that can live with the defaults:

```toml
id = "gb-2bpp-tile"
title = "Game Boy 2bpp tile encoder"
timeout_seconds = 20
```

A custom command, when you need one:

```toml
test_command = ["python", "-m", "pytest", "-q", "tests"]
```

`test_command` is a list of strings. It is not a shell line.

### Add a task

1. Create `tasks/<id>/` with `prompt.md`, `starter/`, and `tests/`.
2. Add `solution/` if you want `model-bench run --provider fake` to pass it.
   Keep the solution out of the prompt.
3. Run `model-bench run --provider fake --model fake --task <id>`.

The id must match `[a-z0-9][a-z0-9_-]*`.

The model is asked to reply with only:

```json
{"files": [{"path": "tile.py", "content": "def encode_2bpp(rows):\n    ...\n"}]}
```

A unified diff is also accepted. Paths stay inside the sandbox.

## Add a provider

A provider is a class with `name` and `complete(self, *, model, messages, timeout)`.
`complete` returns a `Completion` (`text` plus optional token counts and
cost). It must not write files or start the model output. The runner does that.

1. Add the class under `model_bench/providers/`.
2. Map its environment variable in `ENV_VARS` inside
   `model_bench/providers/registry.py`, and construct it from `build_provider`.
3. Add the name to `PROVIDERS` so the CLI and the config accept it.
4. Add a `[[models]]` entry to `model-bench.toml`.

`model_bench/providers/base.py` is the interface. The HTTP providers are
thin clients over `urllib`, which keeps the install free of an HTTP library.
Tests should mock `urllib.request.urlopen` and should not call the network.

## Example report

The table below is **example output**. The numbers are made up so you can
see the columns. They are **not a real benchmark**, and they are not the
result of calling any model.

See also [`docs/example-report.md`](docs/example-report.md) and
[`docs/example-report.html`](docs/example-report.html).

| Provider | Model | Tasks | Pass@1 | Passed after repairs | Pass@1 rate | Pass rate | Input tokens | Output tokens | Cost (USD) | Cost source | Wall time |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: |
| example | placeholder-a | 8 | 5/8 | 7/8 | 62.5% | 87.5% | 12,400 | 3,100 | 0.043200 | estimate | 18.40s |
| example | placeholder-b | 8 | 4/8 | 6/8 | 50.0% | 75.0% | 11,200 | 2,800 | 0.039200 | api | 21.10s |

`Pass@1` is the first attempt, before any repair. `Passed after repairs`
counts a task that passed on the first try or on a later try within the
repair budget. Wall time is the sum of the task runs for that model.

## Development

```bash
python -m pytest
```

The tests are offline. Live providers are exercised with a mocked HTTP
stack. The example tasks are checked by the fake provider, which applies
`solution/` and runs pytest in a sandbox.

GitHub Actions runs that same suite on push and pull request. The workflow
does not set API keys.

## License

[MIT](LICENSE). Copyright 2026 AuthorsWisdom.
