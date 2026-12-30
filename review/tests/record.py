"""Save even a missing or malformed review as data for the QA decision."""

import json
import sys
from pathlib import Path

task, review, output = map(Path, sys.argv[1:])
meta = json.loads((task / "solution/record.json").read_text())
valid = (
    review.is_file() and not review.is_symlink() and 0 < review.stat().st_size <= 65_536
)
if valid:
    (output / "review.json").write_bytes(review.read_bytes())
(output / "identity.json").write_text(
    json.dumps({k: meta[k] for k in ("id", "base", "fix")})
)
(output / "reward.txt").write_text(f"{int(valid)}\n")
