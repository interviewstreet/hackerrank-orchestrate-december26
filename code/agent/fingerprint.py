"""Checksums that prove the dataset files did not change."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from . import config


def fingerprint(dataset: Path) -> dict[str, str]:
    """Return a SHA-256 checksum for every dataset file, keyed by relative path."""
    return {
        path.relative_to(dataset).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(dataset.rglob("*"))
        if path.is_file() and path.name != ".DS_Store"
    }


def save(dataset: Path, target: Path = config.CHECKSUMS_FILE) -> int:
    """Save the checksums and return the number of files."""
    sums = fingerprint(dataset)
    target.write_text(json.dumps(sums, indent=1) + "\n", encoding="utf-8")
    return len(sums)


def changed_files(dataset: Path, saved: Path = config.CHECKSUMS_FILE) -> list[str]:
    """List files that were added, removed or changed since the checksums were saved."""
    before = json.loads(saved.read_text(encoding="utf-8"))
    now = fingerprint(dataset)
    return sorted(name for name in before.keys() | now.keys() if before.get(name) != now.get(name))
