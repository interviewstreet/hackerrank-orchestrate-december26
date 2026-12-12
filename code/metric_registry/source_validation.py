"""Read-only validation of registry source lineage against repository inputs."""
from __future__ import annotations

import csv
import json
import re
import sqlite3
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Iterable

from .models import (
    CSVFieldReference,
    CampaignBriefReference,
    ContractDocumentReference,
    DerivationRuleReference,
    EvidenceSourceSelector,
    MetricRegistry,
    RequestQuestionReference,
    SQLiteRecordReference,
    SourceReference,
)


class SourceReferenceValidationError(ValueError):
    """A registry citation does not resolve to its claimed source."""


_SAFE_SQL_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _resolve_path(project_root: Path, relative_path: str) -> Path:
    if "\\" in relative_path:
        raise SourceReferenceValidationError("source paths must use repository-relative POSIX separators")
    relative = PurePosixPath(relative_path)
    windows = PureWindowsPath(relative_path)
    if relative.is_absolute() or windows.is_absolute() or windows.drive or ".." in relative.parts:
        raise SourceReferenceValidationError(f"source path must remain inside repository: {relative_path!r}")
    try:
        root = project_root.resolve()
        resolved = root.joinpath(*relative.parts).resolve(strict=True)
    except (OSError, RuntimeError, ValueError) as exc:
        raise SourceReferenceValidationError(f"cannot resolve source path {relative_path!r}: {exc}") from exc
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise SourceReferenceValidationError(f"source path escapes repository root: {relative_path!r}") from exc
    if not resolved.is_file():
        raise SourceReferenceValidationError(f"source file does not exist: {relative_path}")
    return resolved


def _read_csv_rows(path: Path) -> list[dict[str, str]]:
    """Read a structurally valid UTF-8 CSV, rejecting ambiguous or ragged rows."""
    try:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream, restkey="__extra_fields__", restval=None, strict=True)
            headers = reader.fieldnames
            if not headers or any(not name or not name.strip() for name in headers):
                raise SourceReferenceValidationError(f"malformed CSV {path}: missing or empty header")
            if len(headers) != len(set(headers)):
                raise SourceReferenceValidationError(f"malformed CSV {path}: duplicate or empty header")
            rows: list[dict[str, str]] = []
            for row in reader:
                if "__extra_fields__" in row or any(value is None for value in row.values()):
                    raise SourceReferenceValidationError(f"malformed CSV {path}: row width does not match header")
                rows.append(row)
            return rows
    except SourceReferenceValidationError:
        raise
    except (csv.Error, OSError, UnicodeDecodeError, ValueError) as exc:
        raise SourceReferenceValidationError(f"malformed CSV {path}: {exc}") from exc


def _validate_heading(text: str, section: str, path: str) -> None:
    headings = {
        match.group(1).strip()
        for line in text.splitlines()
        if (match := re.match(r"^#{1,6}\s+(.+?)\s*#*\s*$", line))
    }
    if section not in headings:
        raise SourceReferenceValidationError(f"heading {section!r} not found in {path}")


def _section_text(text: str, section: str, path: str) -> str:
    lines = text.splitlines()
    for index, line in enumerate(lines):
        match = re.match(r"^(#{1,6})\s+(.+?)\s*#*\s*$", line)
        if not match or match.group(2).strip() != section:
            continue
        level = len(match.group(1))
        end = len(lines)
        for next_index in range(index + 1, len(lines)):
            next_heading = re.match(r"^(#{1,6})\s+", lines[next_index])
            if next_heading and len(next_heading.group(1)) <= level:
                end = next_index
                break
        return "\n".join(lines[index + 1:end])
    raise SourceReferenceValidationError(f"heading {section!r} not found in {path}")


def validate_source_reference(reference: SourceReference, project_root: Path) -> None:
    """Resolve one typed reference without modifying its source."""
    if isinstance(reference, (CampaignBriefReference, ContractDocumentReference)):
        path = _resolve_path(project_root, reference.path)
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise SourceReferenceValidationError(f"cannot read source file {reference.path}: {exc}") from exc
        _validate_heading(text, reference.section, reference.path)
        if isinstance(reference, CampaignBriefReference) and reference.quote is not None:
            if reference.quote not in _section_text(text, reference.section, reference.path):
                raise SourceReferenceValidationError(
                    f"brief quote is not present in {reference.path} section {reference.section!r}"
                )
        return

    if isinstance(reference, RequestQuestionReference):
        path = _resolve_path(project_root, reference.path)
        rows = _read_csv_rows(path)
        matches = [row for row in rows if row.get("case_id") == reference.case_id]
        if not matches:
            raise SourceReferenceValidationError(
                f"request case_id {reference.case_id!r} not found in {reference.path}"
            )
        if len(matches) != 1:
            raise SourceReferenceValidationError(
                f"request case_id {reference.case_id!r} is ambiguous in {reference.path}"
            )
        row = matches[0]
        text = row.get(reference.field_name)
        if text is None or text[reference.span_start:reference.span_end] != reference.quote:
            raise SourceReferenceValidationError(
                f"question span does not match source text for {reference.case_id}"
            )
        return

    if isinstance(reference, CSVFieldReference):
        path = _resolve_path(project_root, reference.path)
        rows = _read_csv_rows(path)
        matches = [row for row in rows if row.get(reference.row_key_field) == reference.row_key]
        if not matches:
            raise SourceReferenceValidationError(
                f"CSV row {reference.row_key_field}={reference.row_key!r} not found in {reference.path}"
            )
        if len(matches) != 1:
            raise SourceReferenceValidationError(
                f"CSV row {reference.row_key_field}={reference.row_key!r} is ambiguous in {reference.path}"
            )
        if matches[0].get(reference.field_name) != reference.expected_value:
            raise SourceReferenceValidationError(
                f"CSV field {reference.field_name!r} does not match row {reference.row_key!r}"
            )
        return

    if isinstance(reference, SQLiteRecordReference):
        path = _resolve_path(project_root, reference.database_path)
        names = [reference.table, *(key.field for key in reference.record_key)]
        if any(not _SAFE_SQL_NAME.fullmatch(name) for name in names):
            raise SourceReferenceValidationError("unsafe SQLite identifier in source reference")
        predicates = " AND ".join(f'"{key.field}"=?' for key in reference.record_key)
        sql = f'SELECT 1 FROM "{reference.table}" WHERE {predicates} LIMIT 2'
        try:
            connection = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)
            try:
                found = connection.execute(sql, tuple(key.value for key in reference.record_key)).fetchall()
            finally:
                connection.close()
        except sqlite3.Error as exc:
            raise SourceReferenceValidationError(
                f"cannot validate {reference.database_path}:{reference.table}: {exc}"
            ) from exc
        if not found:
            identifier = ", ".join(f"{key.field}={key.value}" for key in reference.record_key)
            raise SourceReferenceValidationError(
                f"SQLite record not found in {reference.database_path}:{reference.table} ({identifier})"
            )
        if len(found) > 1:
            identifier = ", ".join(f"{key.field}={key.value}" for key in reference.record_key)
            raise SourceReferenceValidationError(
                f"SQLite record key is ambiguous in {reference.database_path}:{reference.table} ({identifier})"
            )
        return

    if isinstance(reference, DerivationRuleReference):
        validate_source_reference(reference.approval_reference, project_root)
        return

    raise SourceReferenceValidationError(f"unsupported source reference type: {type(reference).__name__}")


def validate_evidence_selector(selector: EvidenceSourceSelector, project_root: Path) -> None:
    """Confirm a declared evidence table and its selected fields exist, read-only."""
    path = _resolve_path(project_root, selector.database_path)
    try:
        connection = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)
        try:
            columns = {
                row[1]
                for row in connection.execute(f'PRAGMA table_info("{selector.table}")').fetchall()
            }
        finally:
            connection.close()
    except sqlite3.Error as exc:
        raise SourceReferenceValidationError(
            f"cannot inspect evidence selector {selector.database_path}:{selector.table}: {exc}"
        ) from exc
    if not columns:
        raise SourceReferenceValidationError(
            f"evidence table does not exist: {selector.database_path}:{selector.table}"
        )
    missing = sorted(set(selector.fields) - columns)
    if missing:
        raise SourceReferenceValidationError(
            f"evidence selector fields missing from {selector.database_path}:{selector.table}: {', '.join(missing)}"
        )


def _all_references(registry: MetricRegistry) -> Iterable[SourceReference]:
    for spec in registry.specifications:
        yield from spec.source_references
        yield from spec.approval_references
        if getattr(spec, "promotion_reference", None) is not None:
            yield spec.promotion_reference
        for constraint in spec.constraints:
            yield from constraint.source_references
        for adjustment in spec.financial_adjustments:
            yield from adjustment.source_references


def _all_selectors(registry: MetricRegistry) -> Iterable[EvidenceSourceSelector]:
    for spec in registry.specifications:
        yield from spec.eligible_evidence_sources


def validate_registry_sources(registry: MetricRegistry, project_root: Path) -> None:
    """Validate every citation and evidence table/field selector read-only."""
    seen: set[str] = set()
    for reference in _all_references(registry):
        key = json.dumps(reference.model_dump(mode="json"), sort_keys=True, ensure_ascii=False)
        if key in seen:
            continue
        seen.add(key)
        validate_source_reference(reference, project_root)
    selector_keys: set[str] = set()
    for selector in _all_selectors(registry):
        key = json.dumps(selector.model_dump(mode="json"), sort_keys=True, ensure_ascii=False)
        if key in selector_keys:
            continue
        selector_keys.add(key)
        validate_evidence_selector(selector, project_root)
