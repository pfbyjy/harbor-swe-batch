"""Run the bundled demo with Harbor's real planner and runner, without Docker.

Only for the controlled demo. Substitute local subprocesses and synthetic result
envelopes for the sandbox queue. Never run untrusted code with this test.
"""

import argparse
import asyncio
import json
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

from harbor.models.task.artifacts import source_host_path
from harbor.models.task.task import Task
from harbor.models.trial.paths import TrialPaths
from harbor.pipeline.local import load_pipeline
from harbor.pipeline.runner import PipelineRun

from results import artifacts_for, inspect

HERE = Path(__file__).resolve().parent


def run(*args, cwd=None):
    subprocess.run(args, check=True, timeout=100, cwd=cwd)


def run_shell(script, trial, task, artifacts, work):
    # Redirect absolute guest paths for this fixture only.
    text = script.read_text()
    paths = {
        "/logs/artifacts": artifacts,
        "/logs/verifier": trial / "verifier",
        "/work/candidate": task / "environment/candidate",
        "/solution": task / "solution",
        "/tests": task / "tests",
        "/work": work,
    }
    text = re.sub(
        r"(?<!\S)(?:" + "|".join(map(re.escape, paths)) + r")(?=/|\s|$)",
        lambda m: shlex.quote(str(paths[m[0]])),
        text,
    )
    run("/bin/sh", "-ec", text, cwd=trial)


class DemoQueue:
    async def submit(self, config):
        trial = config.trials_dir / config.trial_name
        task = config.task.path
        name = Task(task).name
        agent = config.agent.name
        out = source_host_path(TrialPaths(trial).artifacts_dir, "/logs/artifacts")
        out.mkdir(parents=True, exist_ok=True)
        working = trial / "checkout"
        if (task / "environment/repo").is_dir():
            shutil.copytree(task / "environment/repo", working)
        if name == "swe-batch/review":
            assert agent == "codex"
            working.mkdir()
            agent = "oracle"  # Only fixture reviews in the local queue.
        if agent == "oracle":
            run_shell(task / "solution/solve.sh", trial, task, out, working)
        else:
            assert agent == "nop" and working.is_dir()
        run_shell(task / "tests/test.sh", trial, task, out, working)
        score = int((trial / "verifier/reward.txt").read_text())
        data = {
            "id": config.trial_name,
            "task_name": name,
            "agent_info": {"name": agent},
            "verifier_result": {"rewards": {"reward": score}},
        }
        (trial / "result.json").write_text(json.dumps(data))
        return SimpleNamespace(
            **data,
            step_results=[],
            exception_info=None,
            reward_valid=True,
            model_dump=lambda **kw: data,
        )


async def smoke(work, mode):
    repos = work / "inputs"
    run(sys.executable, "-B", HERE / "demo.py", repos)
    if mode == "empty":
        for bundle in repos.glob("*.bundle"):
            bundle.with_suffix(".json").write_text("{}")
    entries = [f"repositories={repos}"]
    if mode == "limited":
        entries.append("max_per_repo=1")
    local = load_pipeline(
        HERE / "pipeline.yaml",
        None,
        None,
        entries,
        overrides={},
        options={"runs_dir": work / "runs"},
        validate_only=False,
    )
    local.describe()
    runner = PipelineRun(local, progress=lambda _: None)
    runner.queue = DemoQueue()
    result = await runner.run()
    assert result["status"] == "completed"
    root = Path(result["run_dir"])
    index = json.loads((root / "result.json").read_text())
    artifacts = artifacts_for(root)
    manifest = inspect(artifacts)
    actual = (manifest["accepted"], manifest["rejected"])
    expected = {"batch": (4, 3), "limited": (0, 2), "empty": (0, 0)}[mode]
    assert actual == expected, manifest
    public = json.loads((root / "outputs.json").read_text())
    assert len(public["tasks"]) == actual[0]
    assert len(public["datasets"]) == int(actual[0] > 0)
    if actual[0]:
        assert len(public["datasets"][0]["tasks"]) == actual[0]
    for decision in manifest["decisions"]:
        if decision["accepted"]:
            assert decision["fail_to_pass"] and decision["pass_to_pass"]
        else:
            assert decision["stage"] == "qa" and decision["qa"]["findings"]
        assert decision["qa"]["reviewer"] == "replay"
    assert manifest["held"] == 0
    allowed = {d["id"] for d in manifest["decisions"] if d["qa"]["verdict"] == "pass"}
    for name in ("baseline", "reference", "check"):
        instances = index["nodes"][name]["instances"]
        assert {
            k for k, v in instances.items() if v["status"] == "completed"
        } == allowed
    if mode == "batch":
        failed_checks = {
            f["check"] for row in manifest["decisions"] for f in row["qa"]["findings"]
        }
        assert {"leakage", "coverage", "fairness"} <= failed_checks
    return artifacts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mode", choices=["batch", "empty", "limited"], default="batch"
    )
    parser.add_argument(
        "--save", type=Path, help="Copy release artifacts to a fresh directory."
    )
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        release_dir = asyncio.run(smoke(Path(tmp).resolve(), args.mode))
        if args.save:
            shutil.copytree(release_dir, args.save)
