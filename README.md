# One Harbor pipeline, two models

Turn Git fixes into SWE-bench-style coding tasks. Choose one model to write the tasks and another to review them.

```sh
uv run harbor pipeline run pipeline.yaml -e docker
```

You need Git, [uv](https://docs.astral.sh/uv/), Docker with Compose and
`ANTHROPIC_API_KEY`. The run makes paid API calls.

[Harbor](https://github.com/harbor-framework/harbor/pull/5094) finds seven fixes in two sample projects.

1. **Haiku** [writes `instruction.md`](write/instruction.md) from the bug report and original code.
2. **Sonnet** [checks the draft](review/instruction.md) against the hidden tests and the fix.
3. **Harbor** runs the tests in Docker. A new test must fail before the fix and pass after it. Existing tests must pass both times.

To swap either model, edit `config.agent` under `write` or `review` in [pipeline.yaml](pipeline.yaml).

**Our run saved five tasks.** Sonnet rejected one test that passed on broken
code and another that required an error message the task never mentioned.

In the run folder, open `outputs.json` for each decision. Look under
`nodes/release/` for `tasks.zip` with the tasks, fixes and hidden tests.
