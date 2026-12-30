"""Test the decisions separately from the reviewer and from the Harbor runner."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from assemble.solution.run import make
from check.solution.run import check
from mine.solution.run import scan
from qa.solution.run import decide
from review.solution.replay import replay
from write.solution.replay import prompt

ROOT = Path(__file__).resolve().parent


class QualityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.work = Path(temp.name)
        shutil.copytree(ROOT / "examples", cls.work / "repositories")
        (cls.work / "limit").write_text("25")
        scan(cls.work, cls.work / "mined")
        cls.tasks = {}
        for src in (cls.work / "mined/candidates").iterdir():
            task = cls.work / src.name / "task"
            brief = cls.work / "mined/briefs" / src.name
            instruction = brief / "instruction.md"
            instruction.write_text(prompt((brief / "issue.md").read_text()))
            make(src, task, instruction)
            review = task.parent / "review"
            (review / "verifier").mkdir(parents=True)
            replay(task, review / "verifier/review.json")
            record = json.loads((task / "solution/record.json").read_text())
            (review / "verifier/identity.json").write_text(
                json.dumps({k: record[k] for k in ("id", "base", "fix")})
            )
            (review / "result.json").write_text(
                json.dumps(
                    {
                        "task_name": "swe-batch/review",
                        "agent_info": {"name": "oracle"},
                        "verifier_result": {"rewards": {"reward": 1}},
                    }
                )
            )
            cls.tasks[src.name] = task

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.trial = Path(temp.name) / "review"
        self.task = self.tasks["ledger-623e989fcb5decb4"]
        shutil.copytree(self.task.parent / "review", self.trial)
        self.path = self.trial / "verifier/review.json"
        self.review = json.loads(self.path.read_text())

    def test_incomplete_reviews_are_held(self):
        for raw in (
            "{",
            "{}",
            self.path.read_text().replace('"line": 3', '"line": 999999'),
            self.path.read_text().replace("instruction.md", "../instruction.md"),
        ):
            self.path.write_text(raw)
            report = decide(self.task, self.trial)
            self.assertEqual(
                (report["status"], report["verdict"]), ("incomplete", "fail")
            )
        self.path.unlink()
        self.assertEqual(decide(self.task, self.trial)["status"], "incomplete")

    def test_minor_issue_vs_leak(self):
        self.review["clarity"].update(
            tier="should_fix", suggestion="Give one more example."
        )
        self.path.write_text(json.dumps(self.review))
        self.assertEqual(decide(self.task, self.trial)["verdict"], "pass")
        self.review["leakage"].update(
            tier="should_fix", suggestion="Remove the answer."
        )
        self.path.write_text(json.dumps(self.review))
        self.assertEqual(decide(self.task, self.trial)["verdict"], "fail")

    def test_no_reusing_a_review_for_a_changed_candidate(self):
        changed = shutil.copytree(self.task, self.trial.parent / "changed")
        (changed / "instruction.md").write_text("New task")
        with self.assertRaises(ValueError):
            replay(changed, self.path)
        with self.assertRaises(ValueError):
            decide(self.tasks["ledger-a1dbb51a6b8f259e"], self.trial)

    def test_exact_answer_even_if_the_reviewer_misses_it(self):
        task = self.tasks["ledger-a1dbb51a6b8f259e"]
        trial = task.parent / "review"
        isolated = shutil.copytree(trial, self.trial.parent / "missed")
        path = isolated / "verifier/review.json"
        record = json.loads(path.read_text())
        record["leakage"]["tier"] = "pass"
        path.write_text(json.dumps(record))
        report = decide(task, isolated)
        self.assertEqual(report["verdict"], "fail")
        self.assertEqual(report["findings"][0]["source"], "literal_match")

    def test_what_the_controls_alone_would_accept(self):
        # Independently exercise all three tasks that the pipeline skips.
        for task in self.tasks.values():
            if decide(task, task.parent / "review")["verdict"] == "pass":
                continue
            for folder, agent in (("base", "nop"), ("fixed", "oracle")):
                trial = task.parent / folder
                tree = shutil.copytree(task / "environment/repo", trial / "checkout")
                if agent == "oracle":
                    subprocess.run(
                        ["git", "apply", task / "solution/fix.patch"],
                        cwd=tree,
                        check=True,
                    )
                subprocess.run(
                    [
                        sys.executable,
                        "-I",
                        "-B",
                        task / "tests/verify.py",
                        tree,
                        trial / "verifier",
                    ],
                    check=True,
                )
                reward = int((trial / "verifier/reward.txt").read_text())
                (trial / "result.json").write_text(
                    json.dumps(
                        {
                            "task_name": "swe-batch/" + task.parent.name,
                            "agent_info": {"name": agent},
                            "verifier_result": {"rewards": {"reward": reward}},
                        }
                    )
                )
            report = check(task.parent)
            weak = task.parent.name == "seats-c4065996be769f6a"
            self.assertEqual(report["accepted"], not weak, report)
            if weak:
                self.assertIn("no new test failed", report["reason"])
