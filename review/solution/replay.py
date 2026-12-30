"""Replay a recorded review for exactly one of the bundled demo tasks."""

import hashlib
import json
import sys
from pathlib import Path


def fingerprint(root):
    result = hashlib.sha256()
    for file in sorted(p for p in root.rglob("*") if p.is_file()):
        result.update(file.relative_to(root).as_posix().encode() + b"\0")
        result.update(hashlib.sha256(file.read_bytes()).digest())
    return result.hexdigest()


def replay(task, target):
    key = json.loads((task / "solution/record.json").read_text())["id"]
    fixture = Path(__file__).with_name("fixtures") / (key + ".json")
    if not fixture.is_file():
        raise ValueError("No recorded demo review for this task. Use live QA.")
    sample = json.loads(fixture.read_text())
    if sample["sha256"] != fingerprint(task):
        raise ValueError("The task changed. Use live QA.")
    target.write_text(json.dumps(sample["review"]))


if __name__ == "__main__":
    replay(*map(Path, sys.argv[1:]))
