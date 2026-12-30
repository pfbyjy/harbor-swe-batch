"""Export a flat Harbor dataset plus a receipt for all candidates, even rejections."""

import json
import shutil
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


def release(src, out):
    scan = json.loads((src / "scan").read_text())
    keys = sorted(scan["candidates"])
    if any(
        sorted(p.name for p in (src / name).iterdir()) != keys
        for name in ["tasks", "qa"]
    ):
        raise ValueError("missing or unexpected task or review")
    dataset = out / "dataset"
    decisions = []
    accepted = 0
    checked = set()
    held = 0
    for key in keys:
        review = json.loads((src / "qa" / key / "report.json").read_text())
        source = src / "tasks" / key
        meta = json.loads((source / "solution/record.json").read_text())
        row = {k: meta[k] for k in ("id", "base", "fix", "repo", "issue_source")}
        if meta["id"] != key or any(
            review[k] != meta[k] for k in ("id", "base", "fix")
        ):
            raise ValueError("candidate identity mismatch")
        if review["verdict"] == "pass" and review["status"] == "complete":
            checked.add(key)
            report = json.loads((src / "reports" / key / "decision.json").read_text())
            if any(report[k] != row[k] for k in row):
                raise ValueError("control identity mismatch")
            report["stage"] = "controls"
        else:
            held += int(review["status"] == "incomplete")
            report = dict(
                row,
                accepted=False,
                stage="qa",
                reason=review["summary"],
                fail_to_pass=[],
                pass_to_pass=[],
            )
        report["qa"] = review
        decisions.append(report)
        if report["accepted"] is True:
            shutil.copytree(source, dataset / key)
            accepted += 1
    if {p.name for p in (src / "reports").iterdir()} != checked:
        raise ValueError("extra or missing control reports")
    manifest = {
        "accepted": accepted,
        "rejected": len(keys) - accepted - held,
        "held": held,
        "scan": scan,
        "decisions": decisions,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    with ZipFile(out / "tasks.zip", "w", ZIP_DEFLATED) as z:
        z.write(out / "manifest.json", "manifest.json")
        for f in sorted(dataset.rglob("*")):
            if f.is_file():
                z.write(f, str(f.relative_to(out)))


if __name__ == "__main__":
    release(*map(Path, sys.argv[1:]))
