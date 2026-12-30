"""Locate and inspect a completed run. Optionally copy the release to a new folder."""

import argparse
import json
import shutil
from pathlib import Path
from zipfile import ZipFile

from harbor.models.task.artifacts import source_host_path
from harbor.models.trial.paths import TrialPaths


def artifacts_for(run):
    index = json.loads((run / "result.json").read_text())
    release = index["nodes"]["release"]["instances"]["default"]["trial_dir"]
    return source_host_path(TrialPaths(run / release).artifacts_dir, "/logs/artifacts")


def inspect(folder):
    doc = json.loads((folder / "manifest.json").read_text())
    accepted = {d["id"] for d in doc["decisions"] if d["accepted"]}
    with ZipFile(folder / "tasks.zip") as archive:
        if json.loads(archive.read("manifest.json")) != doc or archive.testzip():
            raise ValueError("Archive manifest mismatch or damaged file")
        packaged = {
            n.split("/")[1] for n in archive.namelist() if n.startswith("dataset/")
        }
        if packaged != accepted or len(accepted) != doc["accepted"]:
            raise ValueError("Archive does not match the accepted tasks")
    for item in doc["decisions"]:
        state = "accept" if item["accepted"] else "reject"
        if item["qa"]["status"] == "incomplete":
            state = "hold"
        print(f"{state:6}  {item['id']:24}  {item['reason']}")
    print(f"{doc['accepted']} accepted, {doc['rejected']} rejected, {doc['held']} held")
    return doc


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    artifacts = artifacts_for(args.run.resolve())
    inspect(artifacts)
    if args.save:
        artifacts = shutil.copytree(artifacts, args.save)
    print(artifacts / "tasks.zip")
