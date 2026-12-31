# SWE-bench task generation and QA with Harbor Pipelines

This example uses the [Harbor Pipelines extension](https://github.com/harbor-framework/harbor/pull/5094)
to turn Git fixes into coding tasks. [pipeline.yaml](pipeline.yaml) defines
the workflow once. Harbor repeats it for each eligible fix across all input
repositories. Only tasks that pass quality assurance (QA) enter the dataset.

```sh
uv run harbor pipeline run pipeline.yaml -e docker
```

The command uses two [sample repositories](examples). You need Git,
[uv](https://docs.astral.sh/uv/), Docker with Compose and `ANTHROPIC_API_KEY`
for paid model calls.

![Harbor reviews each proposed task. The QA script sends only approved tasks to Docker. Harbor records every decision and exports the tasks that pass.](pipeline.svg)

Haiku [writes `instruction.md`](write/instruction.md) and Sonnet reviews it.
Choose each model under `config.agent` in the `write` and `review` steps.

## How QA works

1. **[Review](review/instruction.md)** checks the instructions, tests, grader
   and fix. It can catch hidden requirements, such as a test that demands
   an error message the task never mentioned.
2. **[The QA script](qa/solution/run.py)** checks the review and its source
   lines. It holds incomplete reviews and rejects tasks with serious defects
   or exposed answers.
3. **[Docker checks](check/solution/run.py)** require a new test to fail before
   the fix and pass after it. Existing tests must pass both times.

In [pipeline.yaml](pipeline.yaml), `foreach` repeats a step for each fix,
`when` sends only approved tasks to testing, and `zip` pairs the two test
results by task ID.

## Use your own repositories

Put one Git bundle per repository in `bundles/`. Use trusted code you can
share with the models.

```sh
uv run harbor pipeline run pipeline.yaml -e docker \
  --input repositories=./bundles \
  --input max_per_repo=50 \
  -n 4
```

With three repositories, this selects up to 150 fixes and runs up to four
trials at once. The default limit is 25 fixes per repository.

<details>
<summary>How to prepare a Git bundle</summary>

```sh
mkdir -p bundles
git -C ../billing bundle create "$PWD/bundles/billing.bundle" HEAD
```

The [scanner](mine/solution/run.py) looks for single-parent commits such as
`fix: ignore void payments`. Put the bug report in the commit body.
Each fix must change only Python files, including source code and tests
under `tests/`.

To select specific commits, put `billing.json` next to `billing.bundle`.
Map each full commit ID to its bug report.

Use a Python project with a `unittest` suite and no extra dependencies.
For other projects, adapt the [task builder](assemble/solution/run.py)
and [test runner](assemble/solution/verify.py).

</details>

In the run folder, open `outputs.json` for each decision. Look under
`nodes/release/` for `tasks.zip` with the accepted tasks, fixes and hidden tests.
