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


def make(candidate, task, instruction):
    row = json.loads((candidate / "record.json").read_text())
    env, solution, tests = (task / n for n in ("environment", "solution", "tests"))
    for folder in (env, solution, tests):
        folder.mkdir(parents=True)
    (task / "task.toml").write_text(CONFIG.format(**row))
    if instruction.stat().st_size > 32_768:
        raise ValueError("The writer's instruction exceeds 32 KiB")
    text = instruction.read_text(encoding="utf-8")
    if not text.strip() or "\0" in text:
        raise ValueError("The writer did not produce a usable instruction")
    (task / "instruction.md").write_text(text, encoding="utf-8")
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
    src, out = map(Path, sys.argv[1:])
    make(src / "candidate", out / "task", src / "instruction")
