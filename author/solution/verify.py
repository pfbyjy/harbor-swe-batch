"""Run old and post-fix tests in separate fresh copies of the submitted workspace."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


def run_suite(dst):
    sys.path.insert(0, str(Path.cwd()))
    suite = unittest.defaultTestLoader.discover("tests", top_level_dir=".")
    n = suite.countTestCases()
    statuses = {}

    class Results(unittest.TestResult):
        def startTest(self, case):
            super().startTest(case)
            if case.id() in statuses:
                raise ValueError("duplicate test ID")
            statuses[case.id()] = "invalid"

        def addSuccess(self, case):
            statuses[case.id()] = "pass"

        def addFailure(self, case, err):
            statuses[case.id()] = "fail"

    result = Results()
    suite.run(result)
    if (
        not n
        or result.testsRun != n
        or len(statuses) != n
        or result.errors
        or result.skipped
        or result.expectedFailures
        or result.unexpectedSuccesses
        or "invalid" in statuses.values()
        or not result.wasSuccessful()
        and "fail" not in statuses.values()
    ):
        raise RuntimeError("missing, unsupported, skipped or broken tests")
    dst.write_text(json.dumps(statuses))


def verify(work, out):
    out.mkdir(parents=True, exist_ok=True)
    script = Path(__file__).resolve()
    report = {"valid": False}
    reward = 0
    try:
        for label in ("controls", "regression"):
            with tempfile.TemporaryDirectory() as scratch:
                root = Path(scratch)
                target = root / "checkout"
                shutil.copytree(
                    work,
                    target,
                    symlinks=True,
                    ignore=shutil.ignore_patterns(".git", "__pycache__"),
                )
                if (target / "tests").is_symlink():
                    raise ValueError("invalid tests directory")
                if (target / "tests").exists():
                    shutil.rmtree(target / "tests")
                shutil.copytree(script.parent / label, target / "tests")
                dest = root / "results.json"
                subprocess.run(
                    [sys.executable, "-I", "-B", str(script), "--suite", str(dest)],
                    cwd=target,
                    timeout=75,
                    check=True,
                )
                report[label] = json.loads(dest.read_text())
        report["valid"] = True
        reward = int(
            all(
                state == "pass"
                for label in ("controls", "regression")
                for state in report[label].values()
            )
        )
    except (ValueError, OSError, subprocess.SubprocessError, shutil.Error) as exc:
        report["error"] = type(exc).__name__
    (out / "checks.json").write_text(json.dumps(report, sort_keys=True))
    (out / "reward.txt").write_text(str(reward) + "\n")


if __name__ == "__main__":
    if sys.argv[1] == "--suite":
        run_suite(Path(sys.argv[2]))
    else:
        verify(Path(sys.argv[1]), Path(sys.argv[2]))
