# SWE-bench task generation and QA with Harbor Pipelines

This example uses the [Harbor Pipelines extension](https://github.com/harbor-framework/harbor/pull/5094)
to turn Git fixes into coding tasks. In [pipeline.yaml](pipeline.yaml),
`foreach` repeats the same steps for each eligible fix across all input
repositories. Only tasks that pass quality assurance (QA) enter the dataset.

```sh
uv run harbor pipeline run pipeline.yaml -e docker
```

The command uses the two [sample repositories](examples). You need Git,
[uv](https://docs.astral.sh/uv/), Docker with Compose and `ANTHROPIC_API_KEY`
for paid model calls.

![Harbor reviews each proposed task. The QA script sends only approved tasks to Docker. Harbor records every decision and exports the tasks that pass.](pipeline.svg)

Haiku [writes `instruction.md`](write/instruction.md) and Sonnet reviews them.
To swap either model, edit `config.agent` under `write` or `review` in [pipeline.yaml](pipeline.yaml).

## How QA works

1. **[Review](review/instruction.md)** looks for unclear instructions, weak
   tests, hidden requirements, grading errors, an incorrect fix or a leaked
   answer.
2. **[The QA script](qa/solution/run.py)** checks the review and its source
   lines. It holds incomplete reviews and rejects tasks with serious problems. For
   example, one test required an exact error message the task never mentioned.
3. **[Docker checks](check/solution/run.py)** run only for approved tasks.
   A new test must fail before the fix and pass after it. Existing tests
   must pass both times.

In [pipeline.yaml](pipeline.yaml), `when` runs the tests only if QA approves the task.
`zip` pairs the before and after results by task ID.

## Use your own repositories

Put one Git bundle per repository in `bundles/`. Use trusted code you can
share with the models.

```sh
uv run harbor pipeline run pipeline.yaml -e docker \
  --input repositories=./bundles \
  --input max_per_repo=50 \
  -n 4
```

With three repositories, Harbor can select up to 150 fixes and run four
trials at once. The default is 25 fixes per repository. The number of
accepted tasks depends on the input and QA results.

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

You can also supply `billing.json` next to `billing.bundle`. Map full commit
IDs to bug reports to select those commits.

This example uses Python’s `unittest` and needs an existing test suite.
For projects with other test tools or dependencies, adapt the
[task builder](assemble/solution/run.py) and [test runner](assemble/solution/verify.py).

</details>

Open `outputs.json` in the run folder for each decision. Look under
`nodes/release/` for `tasks.zip` with the accepted tasks, fixes and hidden tests.
