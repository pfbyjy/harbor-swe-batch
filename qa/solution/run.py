"""Validate review evidence and apply one release policy to every candidate."""

import json
import sys
from pathlib import Path

CHECKS = {
    "clarity": "prompt",
    "coverage": "verifier",
    "fairness": "verifier",
    "integrity": "verifier",
    "reference": "oracle",
    "leakage": "info_leakage",
}


def unique(pairs):
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError("duplicate key in review")
    return record


def validate(review, task):
    if not isinstance(review, dict) or review.keys() != CHECKS.keys():
        raise ValueError("expected all six checks")
    for key, item in review.items():
        if not isinstance(item, dict) or item.get("tier") not in (
            "pass",
            "must_fix",
            "should_fix",
        ):
            raise ValueError(f"{key} has no valid tier")
        required = {"tier", "message", "path", "line"}
        if item["tier"] != "pass":
            required.add("suggestion")
        if not required <= item.keys() <= required | {"suggestion"}:
            raise ValueError(f"{key} has missing or unknown fields")
        for name in item.keys() - {"line"}:
            if not isinstance(item[name], str) or not item[name].strip():
                raise ValueError(f"{key} needs a nonempty {name}")
        # Some agents cite files from their working directory or by absolute path.
        path = item["path"].removeprefix("/work/candidate/").removeprefix("candidate/")
        line = item["line"]
        source = (task / path).resolve()
        if (
            not source.is_relative_to(task.resolve())
            or source.relative_to(task.resolve()).as_posix() != path
            or "\\" in path
            or not path.isprintable()
            or not source.is_file()
            or type(line) is not int
            or not 1 <= line <= len(source.read_bytes().splitlines())
        ):
            raise ValueError(f"{key} has an invalid source citation")
        item["path"] = path
    return review


def patch_leak(task):
    # A narrow deterministic check supplements the reviewer's semantic judgment.
    lines = (task / "solution/fix.patch").read_text(errors="replace").splitlines()
    added = {
        s[1:].strip() for s in lines if s.startswith("+") and not s.startswith("+++")
    }
    for n, line in enumerate((task / "instruction.md").read_text().splitlines(), 1):
        if any(len(code) >= 20 and code in line for code in added):
            return {
                "tier": "must_fix",
                "message": "The prompt quotes a line of the reference change.",
                "path": "instruction.md",
                "line": n,
                "suggestion": "Describe the desired behaviour and remove the replacement code.",
            }


def model_name(agent):
    if agent["name"] == "oracle":
        return "replay"
    model = agent["model_info"]
    return "/".join(part for part in (model.get("provider"), model["name"]) if part)


def decide(task, trial, writer=None):
    metadata = json.loads((task / "solution/record.json").read_text())
    identity = {k: metadata[k] for k in ("id", "base", "fix")}
    evidence = trial / "verifier"
    result = json.loads((trial / "result.json").read_text())
    reviewer = result["agent_info"]["name"]
    if result["task_name"] != "swe-batch/review" or (
        reviewer != "oracle" and not result["agent_info"].get("model_info")
    ):
        raise ValueError("unexpected review trial")
    if json.loads((evidence / "identity.json").read_text()) != identity:
        raise ValueError("review belongs to a different task")
    report = {
        "schema_version": 1,
        "verdict": "fail",
        "status": "incomplete",
        "reviewer": "replay" if reviewer == "oracle" else reviewer,
        **identity,
        "findings": [],
    }
    if writer is not None:
        report["models"] = {
            "writer": model_name(writer),
            "reviewer": model_name(result["agent_info"]),
        }
    try:
        if result["verifier_result"]["rewards"]["reward"] != 1:
            raise ValueError("review file missing or oversized")
        raw = (evidence / "review.json").read_text()
        checks = validate(json.loads(raw, object_pairs_hook=unique), task)
    except (OSError, ValueError, RecursionError) as exc:
        report["summary"] = f"Review incomplete ({type(exc).__name__})"
        if isinstance(exc, ValueError) and not isinstance(exc, UnicodeError):
            report["summary"] = f"Review incomplete. {exc}"
        return report

    report.update(status="complete", checks=checks)
    findings = report["findings"]
    for name, item in checks.items():
        if item["tier"] != "pass":
            findings.append(finding(name, item, "review"))
    leak = patch_leak(task)
    if leak and checks["leakage"]["tier"] == "pass":
        findings.append(finding("leakage", leak, "literal_match"))
    blockers = [f["message"] for f in findings if f["severity"] == "high"]
    report["verdict"] = "fail" if blockers else "pass"
    report["summary"] = " ".join(blockers) or "No blocking findings."
    return report


def finding(name, item, source):
    blocks = name == "leakage" or item["tier"] == "must_fix"
    return {
        "check": name,
        "source": source,
        "dimension": CHECKS[name],
        "severity": "high" if blocks else "low",
        "tier": item["tier"],
        "message": item["message"],
        "suggestion": item["suggestion"],
        "annotations": [
            {
                "path": "/work/candidate/" + item["path"],
                "selector": {"type": "text", "start_line": item["line"]},
            }
        ],
    }


if __name__ == "__main__":
    src, out = map(Path, sys.argv[1:])
    writer = json.loads((src / "writer").read_text())
    report = decide(src / "task", src / "review", writer)
    (out / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    (out / "allow.json").write_text(json.dumps(report["verdict"] == "pass"))
