# SWE-bench task generation and QA with Harbor Pipelines

This example uses the [Harbor Pipelines extension](https://github.com/harbor-framework/harbor/pull/5094)
to build a dataset of coding tasks from Git history. Define the steps once in
[pipeline.yaml](pipeline.yaml). Harbor repeats them for each eligible fix across
all input repositories and exports the tasks that pass quality assurance (QA).

```sh
uv run harbor pipeline run pipeline.yaml -e docker
```

Run from this repo with Git, [uv](https://docs.astral.sh/uv/), Docker with
Compose and `ANTHROPIC_API_KEY`. The models use paid API calls.

```mermaid
flowchart TD
    repos[Git repositories] --> mine[Find fixes]
    subgraph each["For each fix"]
      write[Write instructions] --> build[Assemble task] --> review[Review task] --> qa{Pass QA?}
      qa -->|Yes| orig[Test original code]
      qa -->|Yes| fixed[Test with fix]
      orig --> check{Tests confirm fix?}
      fixed --> check
    end
    mine --> write
    qa -->|Reject or hold| report[Record every decision]
    check -->|No| report
    check -->|Yes| save[Save accepted tasks]
    save --> report
```

## How QA works

1. **[Review](review/instruction.md)** checks the instructions against the code,
   hidden tests and fix. For example, QA rejected a seat booking task because
   a test required an error message the instructions never mentioned.
2. **[The QA script](qa/solution/run.py)** checks all six findings and their
   source lines. It holds incomplete reviews and rejects tasks with serious
   problems or exposed answers.
3. **[Docker checks](check/solution/run.py)** require a new test to fail before
   the fix and pass after it. Existing tests must pass both times.

Haiku writes `instruction.md` and Sonnet reviews it. Change `config.agent`
under `write` or `review` to choose either model independently.

## Use your own repositories

The sample folder contains two Git histories. Replace it with a folder of
Git bundles, one per repository. Use trusted code you can share with the models.

```sh
uv run harbor pipeline run pipeline.yaml -e docker \
  --input repositories=./bundles \
  --input max_per_repo=50 \
  -n 4
```

This run selects up to 50 fixes per repository and runs up to four trials at
once. The default is 25 fixes per repository. QA determines how many tasks
make it into the dataset.

<details>
<summary>Prepare a Git bundle</summary>

```sh
mkdir -p bundles
git -C ../billing bundle create "$PWD/bundles/billing.bundle" HEAD
```

The [scanner](mine/solution/run.py) reads the bug report from the body of a
`fix:` commit. The commit must change Python code and tests under `tests/`.
The example uses `unittest` and needs no extra Python packages. Adapt the
[task builder](assemble/solution/run.py) and [test runner](assemble/solution/verify.py)
for other projects.

</details>

Open `outputs.json` in the run folder for each decision. Find `tasks.zip`
under `nodes/release/` for accepted tasks, fixes and hidden tests.
