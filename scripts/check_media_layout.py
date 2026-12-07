#!/usr/bin/env python3
"""Check that README.md matches where mp4 files are tracked.

Commit 5e4d685 said videos live in GitHub Releases and are not in git.
Commit 725a0be and every later media commit added mp4 files anyway.
This check fails while that claim remains, and it fails if a tracked mp4
sits outside src/v/ or ig-reposts/.

Exit 0 when the tree matches the rule. Exit 1 with a message that names
the fix.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ALLOWED = ("src/v/", "ig-reposts/")
ROOT = Path(__file__).resolve().parents[1]


def tracked_mp4s(root: Path) -> list[str]:
    result = subprocess.run(
        ["git", "ls-files", "-z", "--", "*.mp4"],
        cwd=root,
        check=True,
        capture_output=True,
    )
    return sorted(path.decode() for path in result.stdout.split(b"\0") if path)


def load_paths(root: Path, paths_file: Path | None) -> list[str]:
    if paths_file is None:
        return tracked_mp4s(root)
    text = paths_file.read_text(encoding="utf-8")
    return sorted(line.strip() for line in text.splitlines() if line.strip())


def problems(readme: str, mp4s: list[str]) -> list[str]:
    if not mp4s:
        return []

    folded = readme.casefold()
    errors: list[str] = []
    retired = "not in git" in folded or "not tracked in git" in folded
    if retired:
        errors.append(
            'README.md says videos are "not in git". '
            'Rewrite that sentence so it says videos are "tracked in git" '
            "under src/v/ (public shorts) and ig-reposts/ (Instagram reposts). "
            "Leave the mp4 files in the tree."
        )
    elif "tracked in git" not in folded:
        errors.append(
            'README.md must say videos are "tracked in git" while mp4 files '
            "are tracked. Name src/v/ for public shorts and ig-reposts/ for "
            "Instagram reposts."
        )

    for prefix in ALLOWED:
        if any(path.startswith(prefix) for path in mp4s) and prefix not in readme:
            errors.append(
                f"README.md must mention `{prefix}` because tracked mp4 files "
                f"live there. Add `{prefix}` to the hosting sentence."
            )

    for path in mp4s:
        if not path.startswith(ALLOWED):
            errors.append(
                f"{path} is not under src/v/ or ig-reposts/. "
                "Move it under one of those directories."
            )
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument(
        "--readme",
        type=Path,
        help="README file to check instead of <root>/README.md",
    )
    parser.add_argument(
        "--paths-file",
        type=Path,
        help=(
            "Newline-separated mp4 paths to check instead of git ls-files. "
            "Used to replay an older commit's path list."
        ),
    )
    args = parser.parse_args(argv)
    root = args.root.resolve()
    readme_path = args.readme or (root / "README.md")
    readme = readme_path.read_text(encoding="utf-8")
    mp4s = load_paths(root, args.paths_file)
    found = problems(readme, mp4s)
    if found:
        print("media layout check failed:", file=sys.stderr)
        for item in found:
            print(f"- {item}", file=sys.stderr)
        return 1
    print(f"media layout check passed ({len(mp4s)} mp4 file(s))")
    return 0


if __name__ == "__main__":
    sys.exit(main())
