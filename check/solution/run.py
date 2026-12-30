"""Validate the evidence from the two independent controls."""

import json
import sys
from pathlib import Path


def read(path):
    return json.loads(path.read_text())


def require(ok, message):
    if not ok:
        raise ValueError(message)


def check(root):
    meta = read(root / "task/solution/record.json")
    row = {k: meta[k] for k in ("id", "repo", "base", "fix", "issue_source")}
    row.update(accepted=False, fail_to_pass=[], pass_to_pass=[])
    try:
        receipts, rewards = [], []
        for folder, agent in (("base", "nop"), ("fixed", "oracle")):
            path = root / folder
            trial = read(path / "result.json")
            require(
                trial["task_name"] == "swe-batch/" + meta["id"],
                "task identity mismatch",
            )
            require(trial["agent_info"]["name"] == agent, "unexpected control agent")
            rewards.append(trial["verifier_result"]["rewards"]["reward"])
            receipt = read(path / "verifier/checks.json")
            require(receipt["valid"] is True, "test infrastructure failure")
            require(
                all(
                    receipt[k] and set(receipt[k].values()) <= {"pass", "fail"}
                    for k in ("controls", "regression")
                ),
                "invalid test statuses",
            )
            receipts.append(receipt)
        a, b = receipts
        require(
            a["controls"] == b["controls"] and set(a["controls"].values()) == {"pass"},
            "original controls failed or changed",
        )
        old, pre, post = a["controls"], a["regression"], b["regression"]
        require(
            pre.keys() == post.keys() and old.keys() <= pre.keys(),
            "test inventory mismatch",
        )
        require(set(post.values()) == {"pass"}, "reference fix did not pass")
        require(all(pre[k] == "pass" for k in old), "existing tests changed behaviour")
        row["pass_to_pass"] = sorted(old)
        row["fail_to_pass"] = sorted(
            k for k in pre.keys() - old.keys() if pre[k] == "fail"
        )
        require(row["fail_to_pass"], "no new test failed on the untouched code")
        require(rewards == [0, 1], "unexpected control rewards")
        row.update(accepted=True, reason="verified")
    except (ValueError, KeyError, OSError, TypeError, AttributeError) as exc:
        row["reason"] = str(exc)
    return row


if __name__ == "__main__":
    decision = check(Path(sys.argv[1]))
    (Path(sys.argv[2]) / "decision.json").write_text(json.dumps(decision, indent=2))
