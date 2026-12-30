"""Mine many candidate task bundles from independent Git histories, without checkout."""

import io
import json
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path


def git(repo, *args):
    return subprocess.run(
        ["git", *args],
        cwd=repo,
        check=True,
        capture_output=True,
        timeout=90,
    ).stdout


def unpack(repo, revision, target, *paths):
    data = git(repo, "archive", "--format=tar", revision, *paths)
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as archive:
        if any(not (item.isfile() or item.isdir()) for item in archive):
            raise ValueError("only regular files and directories are supported")
        archive.extractall(target, filter="data")


def scan(src, out):
    cap = json.loads((src / "limit").read_text())
    if type(cap) is not int or cap < 1:
        raise ValueError("limit must be a positive integer")
    roots = src / "repositories"
    bundles = sorted(roots.glob("*.bundle"))
    if not bundles:
        raise ValueError("expected at least one Git bundle")
    candidates = out / "candidates"
    candidates.mkdir(parents=True)
    briefs = out / "briefs"
    briefs.mkdir()
    stats = {"repositories": {}, "skipped": [], "candidates": []}
    seen = set()
    for bundle in bundles:
        slug = bundle.stem
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,40}", slug):
            raise ValueError(f"invalid repository slug {slug!r}")
        # Optional {full_fix_sha: original_issue_text} takes precedence over commit prose.
        issue_file = roots / (slug + ".json")
        issues = json.loads(issue_file.read_text()) if issue_file.exists() else None
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            git(repo, "init", "-q", "--object-format=sha1", "--template=")
            git(repo, "fetch", "-q", "--no-tags", str(bundle.resolve()), "HEAD")
            fields = (
                git(
                    repo,
                    "log",
                    "--first-parent",
                    "-z",
                    "--format=%H%x00%P%x00%B",
                    "FETCH_HEAD",
                )
                .decode(errors="replace")
                .split("\0")
            )
            count = 0
            for fix, parents, message in zip(fields[0::3], fields[1::3], fields[2::3]):
                if count >= cap:
                    break
                if len(parents.split()) != 1:
                    continue
                base = parents.strip()
                message = message.strip()
                if issues is None:
                    if not re.match(r"(?i)^fix(?:\([^)]*\))?[:! ]", message):
                        continue
                    issue = message.partition("\n")[2].strip()
                else:
                    if fix not in issues:
                        continue
                    issue = issues[fix].strip()
                key = f"{slug}-{fix[:16]}"
                try:
                    if not issue:
                        raise ValueError("missing problem statement")
                    if fix in seen:
                        raise ValueError("duplicate commit")
                    changed = (
                        git(
                            repo, "diff", "--no-renames", "--name-only", "-z", base, fix
                        )
                        .decode()
                        .strip("\0")
                        .split("\0")
                    )
                    prod = [f for f in changed if not f.startswith("tests/")]
                    if (
                        not prod
                        or len(prod) == len(changed)
                        or not all(f.endswith(".py") for f in changed)
                    ):
                        raise ValueError(
                            "expected Python source changes and tests/ changes only"
                        )
                    if not git(repo, "ls-tree", "-r", "--name-only", base, "tests/"):
                        raise ValueError("missing base controls")
                    with tempfile.TemporaryDirectory(dir=out) as work:
                        root = Path(work)
                        unpack(repo, base, root / "base")
                        unpack(repo, fix, root / "hidden", "tests")
                        patch = git(
                            repo,
                            "--literal-pathspecs",
                            "diff",
                            "--binary",
                            "--abbrev=7",
                            "--no-renames",
                            base,
                            fix,
                            "--",
                            *prod,
                        )
                        if not patch:
                            raise ValueError("missing reference patch")
                        (root / "fix.patch").write_bytes(patch)
                        record = {
                            "id": key,
                            "repo": slug,
                            "base": base,
                            "fix": fix,
                            "issue": issue,
                            "issue_source": "issue"
                            if issues is not None
                            else "commit_body",
                        }
                        (root / "record.json").write_text(json.dumps(record, indent=2))
                        root.rename(candidates / key)
                    # Give the writer only the report and the code before the fix.
                    brief = briefs / key
                    shutil.copytree(candidates / key / "base", brief / "repo")
                    (brief / "issue.md").write_text(issue + "\n", encoding="utf-8")
                    seen.add(fix)
                    stats["candidates"].append(key)
                    count += 1
                except (
                    ValueError,
                    subprocess.SubprocessError,
                    tarfile.TarError,
                ) as exc:
                    stats["skipped"].append({"id": key, "reason": str(exc)})
            stats["repositories"][slug] = {
                "commits": len(fields) // 3,
                "candidates": count,
            }
    (out / "scan.json").write_text(json.dumps(stats, indent=2))


if __name__ == "__main__":
    scan(*map(Path, sys.argv[1:]))
