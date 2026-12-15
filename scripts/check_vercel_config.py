#!/usr/bin/env python3
"""Fail unless the only vercel.json is src/vercel.json and covers /v/*.mp4.

Commit 725a0be added the same header file at the repo root and under src/.
Production serves src as the project root: /index.html is src/index.html and
/v/*.mp4 is src/v/*.mp4. Vercel reads the vercel.json inside that root, so
the repo-root copy is never applied.

Exit 0 when the tree matches. Exit 1 with a message that names the fix.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KEPT = "src/vercel.json"
CONTENT_TYPE = "video/mp4"
CACHE_CONTROL = "public, max-age=31536000, immutable"


def tracked_paths(root: Path) -> list[str]:
    result = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=root,
        check=True,
        capture_output=True,
    )
    return sorted(path.decode() for path in result.stdout.split(b"\0") if path)


def worktree_vercel_jsons(root: Path) -> list[str]:
    found: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [name for name in dirnames if name != ".git"]
        if "vercel.json" not in filenames:
            continue
        relative = Path(dirpath).relative_to(root).as_posix()
        found.append("vercel.json" if relative == "." else f"{relative}/vercel.json")
    return found


def load_paths(root: Path, paths_file: Path | None) -> list[str]:
    if paths_file is not None:
        text = paths_file.read_text(encoding="utf-8")
        return sorted(line.strip() for line in text.splitlines() if line.strip())
    paths = set(tracked_paths(root))
    paths.update(worktree_vercel_jsons(root))
    return sorted(paths)


def source_regex(source: str) -> re.Pattern[str]:
    """Path-to-regexp source, with `(...)` groups kept and the rest literal."""
    parts: list[str] = []
    index = 0
    while index < len(source):
        if source[index] == "(":
            end = source.find(")", index)
            if end == -1:
                parts.append(re.escape(source[index:]))
                break
            parts.append(source[index : end + 1])
            index = end + 1
            continue
        parts.append(re.escape(source[index]))
        index += 1
    return re.compile("^" + "".join(parts) + "$")


def header_value(route: dict, key: str) -> str | None:
    for item in route.get("headers") or []:
        if not isinstance(item, dict):
            continue
        if item.get("key") == key and isinstance(item.get("value"), str):
            return item["value"]
    return None


def problems(paths: list[str], config_text: str | None) -> list[str]:
    errors: list[str] = []
    vercel_files = [path for path in paths if path == "vercel.json" or path.endswith("/vercel.json")]
    extras = [path for path in vercel_files if path != KEPT]

    if KEPT not in vercel_files:
        errors.append(
            "src/vercel.json is missing. Put the header config there. "
            "Vercel serves this project with root directory src, so only "
            "src/vercel.json is read (/v/*.mp4 is src/v/*.mp4)."
        )
    for path in extras:
        errors.append(
            f"{path} is not read. Vercel serves this project with root "
            "directory src, so only src/vercel.json is applied. Delete "
            f"{path}. Edit src/vercel.json instead."
        )
    if errors:
        return errors

    if config_text is None:
        errors.append(
            "src/vercel.json could not be read. Restore the header config "
            "at src/vercel.json."
        )
        return errors

    try:
        config = json.loads(config_text)
    except json.JSONDecodeError as exc:
        errors.append(
            f"src/vercel.json is not valid JSON ({exc.msg}). "
            "Fix the JSON. Keep a header source of `/v/(.*).mp4`."
        )
        return errors

    routes = config.get("headers") if isinstance(config, dict) else None
    if not isinstance(routes, list):
        errors.append(
            'src/vercel.json needs a "headers" array. Add a route with '
            'source `/v/(.*).mp4`, Content-Type `video/mp4`, and '
            f"Cache-Control `{CACHE_CONTROL}`."
        )
        return errors

    compiled: list[tuple[re.Pattern[str], dict]] = []
    for route in routes:
        if not isinstance(route, dict) or not isinstance(route.get("source"), str):
            continue
        compiled.append((source_regex(route["source"]), route))

    public_urls = [
        "/" + path.removeprefix("src/")
        for path in paths
        if path.startswith("src/v/") and path.endswith(".mp4")
    ]
    for url in public_urls:
        matched = [route for pattern, route in compiled if pattern.match(url)]
        if not matched:
            errors.append(
                f"src/vercel.json does not match {url}. Set the header "
                "source to `/v/(.*).mp4` so every file under src/v/ is covered."
            )
            continue
        route = matched[0]
        content_type = header_value(route, "Content-Type")
        cache_control = header_value(route, "Cache-Control")
        if content_type != CONTENT_TYPE or cache_control != CACHE_CONTROL:
            errors.append(
                f"src/vercel.json matches {url} without the mp4 headers. "
                f"On that route set Content-Type to `{CONTENT_TYPE}` and "
                f"Cache-Control to `{CACHE_CONTROL}`."
            )
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument(
        "--paths-file",
        type=Path,
        help=(
            "Newline-separated tracked paths to check instead of git ls-files. "
            "Used to replay an older commit."
        ),
    )
    parser.add_argument(
        "--config",
        type=Path,
        help="vercel.json contents to check instead of <root>/src/vercel.json",
    )
    args = parser.parse_args(argv)
    root = args.root.resolve()
    paths = load_paths(root, args.paths_file)
    config_path = args.config or (root / KEPT)
    config_text = (
        config_path.read_text(encoding="utf-8") if config_path.is_file() else None
    )
    found = problems(paths, config_text)
    if found:
        print("vercel config check failed:", file=sys.stderr)
        for item in found:
            print(f"- {item}", file=sys.stderr)
        return 1
    covered = sum(
        1 for path in paths if path.startswith("src/v/") and path.endswith(".mp4")
    )
    print(f"vercel config check passed ({covered} public mp4 file(s))")
    return 0


if __name__ == "__main__":
    sys.exit(main())
