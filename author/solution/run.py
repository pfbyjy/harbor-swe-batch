"""Build a portable, single-step Harbor task for each discovered candidate."""

import json
import shutil
import sys
from pathlib import Path

CONFIG = """schema_version = "1.4"
[task]
name = "swe-batch/{id}"
version = "0.1.0"
[metadata.swe]
repository = "{repo}"
base_commit = "{base}"
[environment]
workdir = "/work"
network_mode = "no-network"
cpus = 1
memory_mb = 2048
build_timeout_sec = 600
[agent]
timeout_sec = 900
[verifier]
timeout_sec = 200
"""


def make(candidate, task):
    row = json.loads((candidate / "record.json").read_text())
    env, solution, tests = (task / n for n in ("environment", "solution", "tests"))
    for folder in (env, solution, tests):
        folder.mkdir(parents=True)
    (task / "task.toml").write_text(CONFIG.format(**row))
    (task / "instruction.md").write_text(
        "Fix the following problem in the Python project in /work. "
        "Preserve existing behaviour outside the reported issue. "
        "Change the implementation, leaving tests untouched.\n\n" + row["issue"] + "\n"
    )
    shutil.copytree(candidate / "base", env / "repo")
    (env / "Dockerfile").write_text(
        "FROM python:3.13-bookworm\nWORKDIR /work\nCOPY repo/ /work/\nRUN git --version\n"
    )
    shutil.copyfile(candidate / "fix.patch", solution / "fix.patch")
    shutil.copyfile(candidate / "record.json", solution / "record.json")
    shutil.copytree(candidate / "base/tests", tests / "controls")
    shutil.copytree(candidate / "hidden/tests", tests / "regression")
    shutil.copyfile(Path(__file__).with_name("verify.py"), tests / "verify.py")
    for path, command in [
        (solution / "solve.sh", "cd /work\ngit apply /solution/fix.patch"),
        (tests / "test.sh", "python3 -I -B /tests/verify.py /work /logs/verifier"),
    ]:
        path.write_text("#!/bin/sh\nset -eu\n" + command + "\n")
        path.chmod(0o755)


if __name__ == "__main__":
    make(Path(sys.argv[1]) / "candidate", Path(sys.argv[2]) / "task")
