"""Build two offline Git bundles with a mix of sound and flawed tasks."""

import argparse
import os
import subprocess
import tempfile
from pathlib import Path
from textwrap import dedent, indent


def build(output, repo, source, tests, changes):
    repo.mkdir()
    name = repo.name
    # Ignore user Git settings and inherited repository state, including hooks.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_ATTR_NOSYSTEM="1",
        GIT_AUTHOR_NAME="Demo Maintainer",
        GIT_AUTHOR_EMAIL="maintainer@example.org",
        GIT_COMMITTER_NAME="Demo Maintainer",
        GIT_COMMITTER_EMAIL="maintainer@example.org",
    )

    def git(*args):
        subprocess.run(["git", *args], cwd=repo, env=env, check=True)

    git("init", "-q", "--initial-branch=main", "--object-format=sha1", "--template=")
    (repo / "tests").mkdir()
    (repo / "tests/__init__.py").touch()

    def commit(index, subject, body):
        stamp = f"2025-06-{index + 1:02d}T12:00:00+0000"
        env.update(GIT_AUTHOR_DATE=stamp, GIT_COMMITTER_DATE=stamp)
        (repo / f"{name}.py").write_text(source, encoding="utf-8")
        (repo / f"tests/test_{name}.py").write_text(tests, encoding="utf-8")
        git("add", "--", f"{name}.py", "tests")
        git("commit", "-qm", subject, "-m", body)

    commit(0, f"Add {name} module and initial tests", "Initial release.")
    for index, (title, issue, old, new, test) in enumerate(changes, 1):
        if source.count(old) != 1:
            raise ValueError(f"Ambiguous edit for {title}")
        source = source.replace(old, new)
        tests += "\n" + indent(dedent(test).strip("\n"), "    ") + "\n"
        commit(index, "fix: " + title, issue)
    git("bundle", "create", str(output / f"{name}.bundle"), "HEAD", "refs/heads/main")


def seats(output, repo):
    source = '''"""Bookings use minutes since midnight and one-based seat numbers."""


def overlaps(start, end, other_start, other_end):
    return max(start, other_start) <= min(end, other_end)


def first_block(capacity, size, taken):
    """Return the first seat of a free block, or None if none fits."""
    for first in range(1, capacity - size + 1):
        if all(seat not in taken for seat in range(first, first + size)):
            return first
    return None


def free_count(capacity, holds):
    return capacity - len(holds)
'''
    tests = """import unittest

import seats


class SeatingTests(unittest.TestCase):
    def test_conflicting_bookings(self):
        self.assertTrue(seats.overlaps(540, 630, 600, 660))

    def test_first_open_pair(self):
        self.assertEqual(seats.first_block(8, 2, {1, 2, 4}), 5)

    def test_empty_row(self):
        self.assertEqual(seats.free_count(8, []), 8)
"""
    build(
        output,
        repo,
        source,
        tests,
        [
            (
                "Allow back-to-back bookings",
                (
                    "The booking desk rejects a reservation that starts exactly when the previous "
                    "one ends. Consecutive reservations should be allowed, while reservations "
                    "that share any minutes must still conflict."
                ),
                " <= min(end, other_end)",
                " < min(end, other_end)",
                """
            def test_back_to_back(self):
                self.assertFalse(seats.overlaps(540, 600, 600, 660))
            """,
            ),
            (
                "Offer groups the last seats in a row",
                (
                    "A group cannot book a row when the only available block ends at the final "
                    "seat. The desk should offer the first contiguous block that fits anywhere "
                    "in the row, including one that fills the whole row."
                ),
                "capacity - size + 1",
                "capacity - size + 2",
                """
            def test_pair_at_row_end(self):
                self.assertEqual(seats.first_block(6, 2, {1, 2, 3, 4}), 5)
                self.assertEqual(seats.first_block(4, 4, set()), 1)
            """,
            ),
            # Deliberately weak: the added test passes before this repair.
            (
                "Count repeated holds for a seat only once",
                (
                    "A retry from the ticket office can repeat the same seat in the holds "
                    "list. The free seat count should decrease only once per distinct seat."
                ),
                "capacity - len(holds)",
                "capacity - len(set(holds))",
                """
            def test_two_held_seats(self):
                self.assertEqual(seats.free_count(8, [2, 5]), 6)
            """,
            ),
            (
                "Avoid empty bookings",
                "A group of size zero should never be offered a seat. Return None for size zero.",
                "    for first in range(1, capacity - size + 2):",
                (
                    '    if size < 0:\n        raise ValueError("invalid party")\n'
                    "    if size == 0:\n        return None\n    for first in range(1, capacity - size + 2):"
                ),
                """
            def test_empty_party(self):
                self.assertIsNone(seats.first_block(8, 0, set()))
                with self.assertRaisesRegex(ValueError, "^invalid party$"):
                    seats.first_block(8, -1, set())
            """,
            ),
        ],
    )


def ledger(output, repo):
    source = '''"""Invoice balances use integer cents and ISO calendar dates."""


def outstanding(total, payments):
    """Payments are (amount, status) pairs. Status is pending, posted or void."""
    paid = sum(amount for amount, status in payments if status != "void")
    return total - paid


def overdue(balance, due_date, today):
    return balance > 0 and today >= due_date
'''
    tests = """import unittest

import ledger


class InvoiceTests(unittest.TestCase):
    def test_posted_and_void(self):
        payments = [(150, "posted"), (50, "void")]
        self.assertEqual(ledger.outstanding(500, payments), 350)

    def test_past_due(self):
        self.assertTrue(ledger.overdue(100, "2025-05-01", "2025-05-02"))
        self.assertFalse(ledger.overdue(0, "2025-05-01", "2025-05-02"))
"""
    build(
        output,
        repo,
        source,
        tests,
        [
            (
                "Keep pending payments out of settled balances",
                (
                    "The invoice screen shows a smaller outstanding balance while a payment "
                    "is still pending. Only posted payments should reduce an invoice balance."
                ),
                'status != "void"',
                'status == "posted"',
                """
            def test_pending_payment(self):
                payments = [(75, "pending"), (25, "posted")]
                self.assertEqual(ledger.outstanding(400, payments), 375)
            """,
            ),
            (
                "Allow customers the full invoice due date",
                (
                    "Customers receive overdue notices on the date payment is due. An unpaid "
                    "invoice should become overdue on the following calendar day."
                ),
                "today >= due_date",
                "today > due_date",
                """
            def test_due_today(self):
                self.assertFalse(ledger.overdue(100, "2025-05-01", "2025-05-01"))
            """,
            ),
            (
                "Stop showing negative balances",
                (
                    "The balance should never be negative after an overpayment. "
                    "Replace the return statement with `return max(0, total - paid)`."
                ),
                "return total - paid",
                "return max(0, total - paid)",
                """
            def test_overpaid(self):
                self.assertEqual(ledger.outstanding(25, [(75, "posted")]), 0)
            """,
            ),
        ],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_dir", metavar="INPUT_DIR", type=Path)
    parser.add_argument(
        "--replay",
        action="store_true",
        help="Generate replay.yaml for a Docker run without a model key.",
    )
    args = parser.parse_args()
    output = args.input_dir.resolve()
    if args.replay:
        import yaml

        repo = Path(__file__).resolve().parent
        pipeline = yaml.safe_load((repo / "pipeline.yaml").read_text())
        pipeline["nodes"]["review"]["config"]["agent"] = {"name": "oracle"}
        (repo / "replay.yaml").write_text(yaml.safe_dump(pipeline, sort_keys=False))

    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        seats(output, Path(tmp) / "seats")
        ledger(output, Path(tmp) / "ledger")
