#!/usr/bin/env python3
"""Validate combined review linkage and generated synthesis."""
from __future__ import annotations

import argparse
import pathlib
import re
import subprocess
import sys

import yaml

from review_selection import combined_files, linked_records, load_review

ROOT = pathlib.Path(__file__).resolve().parent.parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", type=pathlib.Path)
    args = parser.parse_args()
    try:
        files = combined_files(ROOT, args.file)
        for path in files:
            review = load_review(path)
            for key in ("id", "status", "title", "reviewed_on", "target", "rahp_review", "security_review"):
                if not review.get(key):
                    raise ValueError(f"{path}: review.{key} required")
            linked_records(ROOT, path, strict=args.file is not None)
            commit = review["target"].get("commit")
            if commit and not re.fullmatch(r"[0-9a-fA-F]{40}", str(commit)):
                raise ValueError(f"{path}: target.commit must be full SHA")
    except (ValueError, OSError, yaml.YAMLError) as exc:
        print(f"ERROR {exc}")
        return 1
    selection = ["--file", str(args.file)] if args.file else []
    rc = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "render_combined_reviews.py"), "--check", *selection],
        cwd=ROOT,
    ).returncode
    if rc:
        return rc
    print(f"Combined-review validation clean: {len(files)} review file(s), linked targets consistent, Markdown current.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
