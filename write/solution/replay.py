"""Rebuild the original example prompts for the recorded reviews in CI."""

from pathlib import Path


def prompt(issue):
    return (
        "Fix the following problem in the Python project in /work. "
        "Preserve existing behaviour outside the reported issue. "
        "Change the implementation, leaving tests untouched.\n\n" + issue
    )


if __name__ == "__main__":
    issue = Path("/work/brief/issue.md").read_text()
    Path("/logs/artifacts/instruction.md").write_text(prompt(issue))
