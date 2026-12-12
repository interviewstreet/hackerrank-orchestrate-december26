"""Deterministic JSON loading, serialization and immutable version storage."""
from __future__ import annotations

import json
import os
import hashlib
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from pydantic import ValidationError

from .models import MetricRegistry
from .source_validation import SourceReferenceValidationError, validate_registry_sources


SUPPORTED_SCHEMA_VERSIONS = frozenset({"1.0.0"})
_REGISTRY_LOCKS_GUARD = threading.Lock()
_REGISTRY_THREAD_LOCKS: dict[str, threading.Lock] = {}


class RegistryLoadError(RuntimeError):
    """Registry file missing, malformed, unsupported or source-invalid."""


class ImmutableRegistryVersionError(RuntimeError):
    """A released registry version cannot be replaced with different content."""


@contextmanager
def _exclusive_registry_lock(target: Path) -> Iterator[None]:
    """Serialize writers to one destination across threads and processes."""
    key = os.path.normcase(str(target.resolve()))
    with _REGISTRY_LOCKS_GUARD:
        thread_lock = _REGISTRY_THREAD_LOCKS.setdefault(key, threading.Lock())
    with thread_lock:
        lock_root = Path(tempfile.gettempdir()) / "codex-metric-registry-locks"
        lock_root.mkdir(parents=True, exist_ok=True)
        lock_name = hashlib.sha256(key.encode("utf-8")).hexdigest() + ".lock"
        lock_path = lock_root / lock_name
        with lock_path.open("a+b") as stream:
            if os.name == "nt":
                import msvcrt

                stream.seek(0, os.SEEK_END)
                if stream.tell() == 0:
                    stream.write(b"\0")
                    stream.flush()
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_LOCK, 1)
                try:
                    yield
                finally:
                    stream.seek(0)
                    msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(stream.fileno(), fcntl.LOCK_EX)
                try:
                    yield
                finally:
                    fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def _canonical_reference_list(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(items, key=lambda item: json.dumps(item, sort_keys=True, ensure_ascii=False, separators=(",", ":")))


def _canonicalize_spec(spec: dict[str, Any]) -> dict[str, Any]:
    spec["source_references"] = _canonical_reference_list(spec.get("source_references", []))
    spec["approval_references"] = _canonical_reference_list(spec.get("approval_references", []))
    spec["eligible_evidence_sources"] = sorted(
        spec.get("eligible_evidence_sources", []),
        key=lambda item: json.dumps(item, sort_keys=True, ensure_ascii=False, separators=(",", ":")),
    )
    spec["constraints"] = sorted(
        spec.get("constraints", []),
        key=lambda item: json.dumps(item, sort_keys=True, ensure_ascii=False, separators=(",", ":")),
    )
    for constraint in spec["constraints"]:
        constraint["source_references"] = _canonical_reference_list(constraint.get("source_references", []))
    spec["financial_adjustments"] = sorted(
        spec.get("financial_adjustments", []),
        key=lambda item: json.dumps(item, sort_keys=True, ensure_ascii=False, separators=(",", ":")),
    )
    for adjustment in spec["financial_adjustments"]:
        adjustment["source_references"] = _canonical_reference_list(adjustment.get("source_references", []))
    return spec


def serialize_registry(registry: MetricRegistry) -> str:
    """Serialize to stable UTF-8 JSON without executing any formula fields."""
    payload = registry.model_dump(mode="json")
    payload["specifications"] = [
        _canonicalize_spec(spec)
        for spec in sorted(payload["specifications"], key=lambda item: item["metric_spec_id"])
    ]
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n"


def load_registry(
    path: str | Path,
    *,
    project_root: str | Path | None = None,
    validate_sources: bool = True,
) -> MetricRegistry:
    """Load a registry, validate its schema and optionally verify all citations."""
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise RegistryLoadError(f"cannot read metric registry {path}: {exc}") from exc
    try:
        document = json.loads(text)
    except json.JSONDecodeError as exc:
        raise RegistryLoadError(f"invalid JSON in metric registry {path} at line {exc.lineno}, column {exc.colno}") from exc
    if not isinstance(document, dict):
        raise RegistryLoadError(f"metric registry {path} must contain a JSON object")
    try:
        registry = MetricRegistry.model_validate(document)
    except ValidationError as exc:
        raise RegistryLoadError(f"metric registry validation failed for {path}: {exc}") from exc
    if registry.version.schema_version not in SUPPORTED_SCHEMA_VERSIONS:
        raise RegistryLoadError(
            f"unsupported metric registry schema_version {registry.version.schema_version!r}; "
            f"supported versions: {', '.join(sorted(SUPPORTED_SCHEMA_VERSIONS))}"
        )
    if validate_sources:
        root = Path(project_root) if project_root is not None else Path(__file__).resolve().parents[2]
        try:
            validate_registry_sources(registry, root)
        except SourceReferenceValidationError as exc:
            raise RegistryLoadError(f"metric registry source validation failed: {exc}") from exc
    return registry


def registry_path(directory: str | Path, registry_version: str) -> Path:
    return Path(directory) / f"registry-v{registry_version}.json"


def save_registry(registry: MetricRegistry, directory: str | Path) -> Path:
    """Atomically save one version; never replace different released content."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    target = registry_path(directory, registry.version.registry_version)
    content = serialize_registry(registry)

    with _exclusive_registry_lock(target):
        return _save_registry_locked(registry, directory, target, content)


def _save_registry_locked(
    registry: MetricRegistry,
    directory: Path,
    target: Path,
    content: str,
) -> Path:
    if target.exists():
        try:
            existing = load_registry(target, validate_sources=False)
        except RegistryLoadError as exc:
            raise ImmutableRegistryVersionError(
                f"cannot safely replace existing registry {target}: {exc}"
            ) from exc
        if existing.version.registry_version != registry.version.registry_version:
            raise ImmutableRegistryVersionError(f"registry version mismatch at {target}")
        existing_content = serialize_registry(existing)
        if existing.version.released and existing_content != content:
            raise ImmutableRegistryVersionError(
                f"released registry version {registry.version.registry_version} is immutable"
            )
        if existing_content == content:
            return target

    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="\n", dir=directory,
            prefix=".metric-registry-", suffix=".tmp", delete=False,
        ) as temporary:
            temporary.write(content)
            temporary_path = Path(temporary.name)
        os.replace(temporary_path, target)
    except OSError:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
        raise
    return target
