"""Which spaces should this workflow run handle? Prints their keys as JSON, for the job matrix.

    python scripts/pick_spaces.py                             every space
    python scripts/pick_spaces.py --changed-since <commit>    those that changed since then (a merge)
    python scripts/pick_spaces.py --space <key>               the one asked for, or 'all' (Run workflow)

A change in config/ concerns every space. A change in spaces/<key>/ concerns that one.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import space_lib as S                                                      # noqa: E402

VERSION_TAG = re.compile(r"genie-(.+)-(?:dev|qa|prod)-(?:v\d+|current)")


def changed(files: list[str] | None, keys: list[str]) -> list[str]:
    if files is None or any(f.startswith("config/") for f in files):
        return keys
    return [k for k in keys if any(f.startswith(f"spaces/{k}/") for f in files)]


def files_since(commit: str) -> list[str] | None:
    """The files that changed, or None if git can't tell (a new branch, or rewritten history)."""
    diff = subprocess.run(["git", "diff", "--name-only", "--no-renames", commit, "HEAD"], cwd=S.ROOT,
                          capture_output=True, text=True)
    return diff.stdout.splitlines() if diff.returncode == 0 else None


def asked_for(space: str, keys: list[str], tag: str = "", one: bool = False) -> list[str]:
    """The space someone typed. `tag` is the version tag the run started from; `one` rules out 'all'."""
    space = space.strip()
    if not space and len(keys) == 1:
        space = keys[0]
    if space != "all" and space not in keys:
        raise SystemExit(f"There is no space {space!r} here. Spaces: {', '.join(keys) or 'none yet, run bootstrap'}")
    version = VERSION_TAG.fullmatch(tag)
    if version and version[1] != space:
        raise SystemExit(f"{tag} is a version of the space {version[1]!r}, not of {space!r}. "
                         f"Going back to an earlier version is done one space at a time.")
    if one and space == "all":
        raise SystemExit("Overwriting UI edits is done one space at a time, not for 'all'.")
    return keys if space == "all" else [space]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--changed-since", metavar="COMMIT")
    ap.add_argument("--space")
    ap.add_argument("--one", action="store_true", help="refuse 'all'")
    args = ap.parse_args(argv)
    keys = S.space_keys()
    if args.space is not None:
        tag = os.environ.get("GITHUB_REF_NAME", "") if os.environ.get("GITHUB_REF_TYPE") == "tag" else ""
        keys = asked_for(args.space, keys, tag, args.one)
    elif args.changed_since is not None:
        keys = changed(files_since(args.changed_since), keys)
    print("Spaces:", ", ".join(keys) or "none (a space is added with the workflow '1 · Bootstrap')")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as fh:
            fh.write(f"spaces={json.dumps(keys)}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
