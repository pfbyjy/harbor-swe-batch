"""Check the report, reviews and ZIP saved by the Docker example."""

import json
import sys
from pathlib import Path
from zipfile import ZipFile

run = Path(sys.argv[1])
outputs = json.loads((run / "outputs.json").read_text())
report = outputs["manifest"]
rows = report["decisions"]
accepted = {row["id"] for row in rows if row["accepted"]}
assert (report["accepted"], report["rejected"], report["held"]) == (
    int(sys.argv[2]), int(sys.argv[3]), 0
)
assert {row["id"] for row in rows} == set(report["scan"]["candidates"])
assert {task["name"] for task in outputs["tasks"]} == {"swe-batch/" + key for key in accepted}
assert len(outputs["datasets"]) == bool(accepted)
for row in rows:
    saved = Path("review/solution/fixtures") / (row["id"] + ".json")
    assert row["qa"]["checks"] == json.loads(saved.read_text())["review"], row["id"]
    if row["accepted"]:
        assert row["fail_to_pass"] and row["pass_to_pass"], row["id"]
    else:
        assert row["qa"]["findings"], row["id"]

archive, = run.glob("nodes/release/*/artifacts/logs/artifacts/tasks.zip")
with ZipFile(archive) as z:
    assert z.testzip() is None
    assert json.loads(z.read("manifest.json")) == report
    assert {name.split("/")[1] for name in z.namelist() if name.startswith("dataset/")} == accepted
    for key in accepted:
        assert z.read(f"dataset/{key}/instruction.md").strip()
