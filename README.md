# From Git fixes to SWE-bench tasks in one Harbor run

This [Harbor pipeline](pipeline.yaml) turns Git fixes into coding tasks.
It uses one model to write each task and another to review it.

```sh
uv run harbor pipeline run pipeline.yaml -e docker
```

You need [uv](https://docs.astral.sh/uv/), Git and a running Docker engine with Compose.
Set `ANTHROPIC_API_KEY` in your shell. The run uses paid model calls.

## What happens in one run

Harbor finds seven fixes in the two [sample projects](examples).

1. **Haiku writes** `instruction.md` from the bug report and the original code.
   For example, an invoice for $500 shows −$100 after a $600 payment. It should show $0.
2. **Sonnet reviews** the instructions against the fix and the hidden tests.
   It checks for missing requirements and hints that give away the answer.
3. **Harbor runs the tests in Docker** before and after the fix. A new test
   must fail first and pass after the fix. Existing tests must pass both times.

Change `config.agent` under `write` or `review` in [pipeline.yaml](pipeline.yaml)
to swap either model.

Harbor prints the run folder. Open `outputs.json` there for each decision.
The `release` step saves accepted tasks in `tasks.zip`, including the fixes
and hidden tests.
