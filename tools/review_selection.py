"""Resolve Toolkit review records without crossing working/exemplar boundaries."""
from pathlib import Path
import os
import re

import yaml

from review_target import archive_target, validate_archive_target


def checked_path(root, path, *, required=True):
    if root not in path.parents:
        raise ValueError(f"review path is outside {root}: {path}")
    if path.resolve() != path:
        raise ValueError(f"review path must not contain symbolic links: {path}")
    if required and not path.is_file():
        raise ValueError(f"missing selected review file: {path.relative_to(root)}")
    return path


def load_review(path):
    with path.open(encoding="utf-8") as file:
        data = yaml.safe_load(file)
    if not isinstance(data, dict) or not isinstance(data.get("review"), dict) or not data["review"]:
        raise ValueError(f"expected a nonempty review mapping in {path}")
    return data["review"]


def select_record(root, mode, slug, storage=None):
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
        raise ValueError("--slug must use lowercase letters, digits and single hyphens")
    working_name, exemplar_root, exemplar_name, output = {
        "rahp": ("pressure-test.yaml", "examples", "pressure-test.yaml", "README.md"),
        "security": ("security-findings.yaml", "examples/security-hardening", "findings.yaml", "SECURITY_REVIEW.md"),
        "combined": ("combined-review.yaml", "examples/combined", "combined-review.yaml", "COMBINED_REVIEW.md"),
    }[mode]
    working = root / ".rahp" / "reviews" / slug
    candidates = []
    if storage != "exemplar" and (working.exists() or working.is_symlink()):
        if storage == "working" or mode == "combined" or (working / working_name).exists():
            candidates.append(working / working_name)
    if storage != "working":
        candidates.extend((root / exemplar_root).glob(f"**/{slug}/{exemplar_name}"))
    if len(candidates) != 1:
        raise ValueError(f"expected one selected {mode} review for slug {slug!r}, found {len(candidates)}")
    path = checked_path(root, candidates[0])
    if mode == "security" and path.name == "findings.yaml" and slug == "cross-spec":
        output = "COMPOSITION_THREAT_MODEL.md"
    checked_path(root, path.with_name(output), required=False)
    return path


def combined_files(root, file=None, slug=None):
    if file is not None:
        return [checked_path(root, root / file)]
    if slug is not None:
        return [select_record(root, "combined", slug)]
    return sorted(root.glob("examples/combined/**/combined-review.yaml"))


def linked_records(root, path, *, strict=False):
    checked_path(root, path)
    review = load_review(path)
    target = review.get("target")
    if not isinstance(target, dict) or not target:
        raise ValueError(f"{path}: review.target must be a nonempty mapping")
    working = root / ".rahp" / "reviews" in path.parents
    archive = archive_target(target)
    if archive:
        validate_archive_target(target)
    elif working and not all(isinstance(target.get(key), str) and target[key].strip()
                             for key in ("repository", "version", "commit")):
        raise ValueError(f"{path}: working Git review requires repository, version and commit")
    records = {}
    for mode, name, output in (
        ("rahp", "pressure-test.yaml", "README.md"),
        ("security", "security-findings.yaml" if working else "findings.yaml", "SECURITY_REVIEW.md"),
    ):
        key = f"{mode}_review"
        ref = review.get(key)
        if not isinstance(ref, str) or not ref or Path(ref).is_absolute():
            raise ValueError(f"{path}: {key} must be a relative record path")
        if working and ref != name:
            raise ValueError(f"{path}: {key} must reference the selected review's sibling {name}")
        raw = path.parent / ref
        # Resolve '..' in legacy exemplar links without following symbolic links.
        record = Path(os.path.normpath(raw))
        if (not working and root / "examples" not in record.parents) or record.name != name:
            raise ValueError(f"{path}: invalid {key} path: {ref}")
        if raw.resolve() != record:
            raise ValueError(f"{path}: invalid {key} symbolic link: {ref}")
        checked_path(root, record)
        if mode == "security" and not working and record.parent.name == "cross-spec":
            output = "COMPOSITION_THREAT_MODEL.md"
        checked_path(root, record.with_name(output), required=False)
        other_review = load_review(record)
        if (mode == "security" and "external_alignment_scope" in other_review
                and review.get("status") != "in-progress"):
            raise ValueError(f"{path}: combined review must remain in-progress while security alignment is not assessed")
        other_target = other_review.get("target")
        if not isinstance(other_target, dict):
            raise ValueError(f"{record}: review.target must be a mapping")
        if archive != archive_target(other_target):
            raise ValueError(f"{path}: {key} uses a different target kind")
        if archive:
            validate_archive_target(other_target)
            fields = ("evidence_pin", "source_uri", "version", "source_access", "publisher_authenticity")
        else:
            fields = ("repository", "commit", "version") if working else ("repository", "commit")
        for field in fields:
            if (archive or target.get(field)) and other_target.get(field) != target.get(field):
                raise ValueError(f"{path}: {key} target.{field} differs from combined target")
        if strict and not other_target:
            raise ValueError(f"{record}: review.target must be nonempty")
        records[mode] = record
    return records
