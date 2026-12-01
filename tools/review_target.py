"""Provenance checks for the Toolkit's review CLI and generated review records."""
import hashlib
import re
from urllib.parse import urlsplit


def archive_target(target):
    pin = target.get("evidence_pin")
    return (isinstance(pin, str) and pin.startswith("sha256:")) or any(
        field in target for field in ("source_uri", "source_access", "publisher_authenticity")
    )


def validate_archive_target(target):
    pin = target.get("evidence_pin")
    if not isinstance(pin, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", pin):
        raise ValueError("target.evidence_pin must be sha256: followed by 64 lowercase hex digits")
    if any(key in target for key in ("repository", "commit", "secondary_commit", "commits", "repositories")):
        raise ValueError("retained-document target cannot contain Git provenance fields")
    for field in ("version", "source_uri", "source_access", "publisher_authenticity"):
        if not isinstance(target.get(field), str) or not target[field].strip():
            raise ValueError(f"retained-document target.{field} is required")
    uri = urlsplit(target["source_uri"])
    if uri.scheme != "https" or not uri.hostname or uri.username or uri.password:
        raise ValueError("target.source_uri must be the original HTTPS publication locator")


def verify_archive(target, path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    if f"sha256:{digest.hexdigest()}" != target["evidence_pin"]:
        raise ValueError("retained source SHA-256 mismatch")


def target_rows(target, cell, labels=("Target repository", "Target version", "Target commit")):
    if archive_target(target):
        return [
            f"| Target source | {cell(target.get('source_uri'))} |",
            f"| Target version | {cell(target.get('version'))} |",
            f"| Evidence pin | `{cell(target.get('evidence_pin'))}` |",
            f"| Evidence access | {cell(target.get('source_access'))} |",
            f"| Publisher authenticity | {cell(target.get('publisher_authenticity'))} |",
        ]
    repository, version, commit = labels
    return [
        f"| {repository} | `{cell(target.get('repository'))}` |",
        f"| {version} | {cell(target.get('version'))} |",
        f"| {commit} | `{cell(target.get('commit'))}` |",
    ]
