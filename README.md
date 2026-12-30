# From Git history to a batch of SWE-bench-style tasks

Give [the pipeline](pipeline.yaml) several repositories. It discovers fixes, builds one Harbor task per candidate, reviews each task and runs two controls on the ones that pass QA. It exports the accepted tasks and a manifest explaining every decision.

The example uses two small Git histories generated locally. **Seven candidates produce four accepted tasks and three rejections** with the recorded reviews. Two of the rejections would pass both execution controls.

This demo uses [Alex Shaw’s Harbor pipelines PR #5094](https://github.com/harbor-framework/harbor/pull/5094). [pyproject.toml](pyproject.toml) pins [a689238](https://github.com/harbor-framework/harbor/commit/a68923823df3adf21bbb8b6cff1238c8ff66113f) on `codex/harbor-pipelines`. The examples are original and separate from the official SWE-bench datasets.

## Quick start

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and Git. Run these commands on Linux or macOS. The first run downloads Python and Harbor’s dependencies. This path needs no Docker or model credentials.

```sh
git clone https://github.com/pfbyjy/harbor-swe-batch.git
cd harbor-swe-batch
uv sync --python 3.13
uv run python smoke.py --save local-results
```

Open `local-results/manifest.json` for the reviews, source citations and named test results. The four accepted tasks are under `local-results/dataset/`. The distributable archive is `local-results/tasks.zip`. Use a fresh output directory when you repeat a run.

[smoke.py](smoke.py) runs the PR’s planner, task builds, mounts, runner and output validation. It uses local subprocesses for the bundled examples, replays recorded source reviews and supplies synthetic trial envelopes. It executes the Python tests twice per accepted candidate, first on the base and then on the patched checkout. Use it only for the supplied fixtures.

## What QA catches

| Candidate | Would both controls accept it? | Why QA rejects it |
| --- | --- | --- |
| [Overpayment](review/solution/fixtures/ledger-a1dbb51a6b8f259e.json) | Yes | The issue includes the exact replacement line. |
| [Zero-size booking](review/solution/fixtures/seats-d66f97a6b0416167.json) | Yes | The hidden test requires a specific exception message for negative sizes. The issue only covers zero. |
| [Repeated seat hold](review/solution/fixtures/seats-c4065996be769f6a.json) | No | The new test supplies two distinct seats, so it also passes before the repair. |

The four accepted tasks cover pending payments, the invoice due date, back-to-back bookings and a block of seats ending at the last seat. [The tests](test_qa.py) independently run both controls on the three rejected tasks to verify the table.

```mermaid
flowchart TD
    A["Git bundles"] --> B["Mine candidate fixes"]
    B --> C["Build one task per fix"]
    C --> D["Review source and tests"]
    D --> E{"Validate QA report"}
    E -->|Pass| F["No-op trial"]
    E -->|Pass| G["Reference trial"]
    F --> H["Compare test results by task ID"]
    G --> H
    E -->|Reject or hold| I["Record every decision"]
    H --> I
    I --> J["Export accepted tasks and manifest"]
```

## Run the same example in Docker

Use a running Docker daemon with Linux containers and Compose. The demo needs access to pull the Python base image and Harbor’s network helper. Each run name must be new.

```sh
uv run python demo.py inputs --replay
uv run harbor pipeline validate replay.yaml
uv run harbor pipeline plan replay.yaml --json
uv run harbor pipeline run replay.yaml -e docker -n 3 --run-name swe-demo
uv run python results.py runs/swe-demo --save docker-results
```

The generated `replay.yaml` changes only the review agent to Harbor’s oracle. It reads the [recorded reviews](review/solution/fixtures) and checks a fingerprint of every task file before replay. Modified or unfamiliar tasks cannot reuse those judgments. The planner learns the size of the batch after mining. The full replay runs 35 trials across eight nodes.

## Run with a live reviewer

Use [pipeline.yaml](pipeline.yaml) for new inputs. Its review node uses Harbor’s Codex agent with `openai/gpt-5.4-mini`. Set `OPENAI_API_KEY` in your shell first. This sends task material to the model provider and incurs API costs. Change the model in the review node if needed. Global agent overrides also change the control trials.

```sh
uv run python demo.py inputs
uv run harbor pipeline validate pipeline.yaml
uv run harbor pipeline run pipeline.yaml -e docker -n 3 --run-name swe-live
uv run python results.py runs/swe-live
```

Live judgments can differ from the recorded examples. Every decision includes the reviewer mode. The live graph never falls back to a recorded review.

## Use your own repositories

Start with trusted, dependency-free Python projects using `unittest`, a `tests/__init__.py` and no symlinks. Name bundles with short lowercase slugs. Use histories you can share, and check for secrets before creating bundles. Each bundle contains the history reachable from HEAD.

```sh
mkdir my-inputs
git -C /path/to/repo-a bundle create "$PWD/my-inputs/repo-a.bundle" HEAD
git -C /path/to/repo-b bundle create "$PWD/my-inputs/repo-b.bundle" HEAD
uv run harbor pipeline run pipeline.yaml -e docker -n 3 --input repositories=./my-inputs --input max_per_repo=50 --run-name my-batch
uv run python results.py runs/my-batch
```

[The miner](mine/solution/run.py) walks first-parent history newest first. It selects single-parent fixes with Python implementation changes and Python test changes under `tests/`. It deduplicates commits across repositories and caps candidates at 25 per repository by default.

Supply an optional `repo-a.json` next to `repo-a.bundle` mapping full fix commit IDs to original issue text. This restricts mining to the listed commits. Otherwise the miner looks for fix-prefixed subjects and uses the commit body as the issue. For larger projects adapt [the task builder](author/solution/run.py) and [test runner](author/solution/verify.py) to install dependencies and use the project’s test command.

## How the gate works

1. **Review.** One [source review](review/instruction.md) checks clarity, coverage, fairness, grading integrity, reference correctness and leakage. The reviewer can see the prompt, starter files, hidden tests and patch. Each judgment cites a file and line.
2. **QA.** [The policy](qa/solution/run.py) checks that every citation exists and emits a Harbor `qa-report/v1`. A material defect or any leak blocks the task. Minor issues remain visible. A literal match against added patch lines can also flag a leaked fix. Missing or malformed review content puts the task on hold. A failed Harbor trial can halt the pipeline.
3. **Controls.** Each cleared task runs twice in fresh workspaces. Original tests must pass on both versions. At least one new assertion must fail on the untouched code and pass with the reference patch. [The comparison](check/solution/run.py) also checks test identities, complete results and rewards of 0 and 1.
4. **Release.** [The exporter](release/solution/run.py) joins the reports by task ID and revision. Only accepted tasks enter the dataset. The manifest contains every candidate, including rejections and holds. The typed `tasks` and `datasets` outputs let another Harbor node consume the result. Both lists are empty if nothing qualifies.

The exported tasks contain private test suites and reference fixes. Give a coding agent only the task prompt and starter environment. The example assumes trusted code and omits separate trajectory reviews, adversarial trials and dataset-wide diversity checks.

## Run the checks

```sh
uv run python -m unittest -v test_qa
uv run python smoke.py --mode limited
uv run python smoke.py --mode empty
```

The limited run keeps the newest candidate in each repository. Both are rejected before the controls. The empty run supplies empty issue maps and still produces a manifest and archive.
