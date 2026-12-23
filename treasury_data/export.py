"""Reusable, explicit row-quality checks and reproducible export formats."""

from __future__ import annotations

import csv
import hashlib
import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _missing(value: Any) -> bool:
    return value is None or (isinstance(value, str) and value.strip().lower() in ("", "null", "none"))


def audit_rows(rows: list[dict[str, Any]], *, key_fields: tuple[str, ...] = (),
               required_fields: tuple[str, ...] = ()) -> dict[str, Any]:
    """Reject schema drift, blank/duplicate keys and missing required fields.

    Non-key source nulls are preserved and reported, not silently imputed.
    """
    if not rows:
        raise ValueError("Empty dataset; no export written")
    if not isinstance(rows[0], dict) or not rows[0]:
        raise ValueError("Expected nonempty row objects")
    fields = list(rows[0])
    expected = set(fields)
    if not all(isinstance(field, str) for field in fields):
        raise ValueError("Expected string field names")
    missing_fields = (set(required_fields) | set(key_fields)) - expected
    if missing_fields:
        raise ValueError(f"Missing requested fields: {sorted(missing_fields)}")
    seen = set()
    nulls = dict.fromkeys(fields, 0)
    for index, row in enumerate(rows, 1):
        if not isinstance(row, dict) or set(row) != expected:
            raise ValueError(f"Schema drift at row {index}")
        for field, value in row.items():
            if _missing(value):
                nulls[field] += 1
        for field in required_fields:
            if _missing(row[field]):
                raise ValueError(f"Required value missing at row {index}: {field}")
        if key_fields:
            if any(_missing(row[field]) for field in key_fields):
                raise ValueError(f"Blank key at row {index}")
            key = tuple(json.dumps(row[field], sort_keys=True, ensure_ascii=False, allow_nan=False)
                        for field in key_fields)
            if key in seen:
                raise ValueError(f"Duplicate key at row {index}")
            seen.add(key)
    return {
        "status": "PASS_WITH_WARNINGS" if any(nulls.values()) else "PASS",
        "row_count": len(rows), "fields": fields, "null_counts": nulls,
        "key_fields": list(key_fields), "required_fields": list(required_fields),
        "unique_key_count": len(seen) if key_fields else None,
        "key_uniqueness_checked": bool(key_fields),
    }


def _csv_value(value: Any) -> Any:
    if isinstance(value, (dict, list, bool)):
        return json.dumps(value, ensure_ascii=False, allow_nan=False)
    return "" if value is None else value


def export_dataset(output_dir: str | Path, rows: list[dict[str, Any]],
                   metadata: dict[str, Any], *, key_fields: tuple[str, ...] = (),
                   required_fields: tuple[str, ...] = ()) -> dict[str, Any]:
    """Write an audited data bundle in a new directory (never overwrite it).

    CSV contains raw field values; JSONL preserves exact JSON types. A manifest
    records the byte sizes and SHA-256 digests of all exported files.
    """
    quality = audit_rows(rows, key_fields=key_fields, required_fields=required_fields)
    target = Path(output_dir)
    if target.exists():
        raise FileExistsError(f"Output directory already exists: {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent, prefix=".treasury-export-") as tmp:
        stage = Path(tmp) / "bundle"
        stage.mkdir()
        with (stage / "data.jsonl").open("w", encoding="utf-8", newline="\n") as handle:
            for row in rows:
                handle.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
        with (stage / "data.csv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=quality["fields"], lineterminator="\n")
            writer.writeheader()
            for row in rows:
                writer.writerow({key: _csv_value(value) for key, value in row.items()})
        if metadata.get("expected_total_rows", len(rows)) != len(rows):
            raise ValueError("API total-count does not match export row count")
        for name, value in (
            ("quality_report.json", quality),
            ("collection_metadata.json", {**metadata, "collected_at_utc": datetime.now(timezone.utc).isoformat()}),
        ):
            (stage / name).write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
                                      encoding="utf-8", newline="\n")
        manifest = {
            "hash_algorithm": "sha256",
            "row_count": len(rows),
            "files": {p.name: {"bytes": p.stat().st_size,
                               "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
                      for p in sorted(stage.iterdir())},
        }
        (stage / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n",
                                             encoding="utf-8", newline="\n")
        # A second check avoids replacing an existing export in normal use.
        if target.exists():
            raise FileExistsError(f"Output directory already exists: {target}")
        stage.rename(target)
    return quality


def verify_dataset(output_dir: str | Path) -> dict[str, Any]:
    """Verify generic export integrity, row counts, CSV and audit without HTTP."""
    target = Path(output_dir)
    manifest = json.loads((target / "manifest.json").read_text(encoding="utf-8"))
    names = {"data.jsonl", "data.csv", "collection_metadata.json", "quality_report.json"}
    if manifest.get("hash_algorithm") != "sha256" or set(manifest["files"]) != names:
        raise ValueError("Invalid generic bundle manifest")
    for name, entry in manifest["files"].items():
        data = (target / name).read_bytes()
        if len(data) != entry["bytes"] or hashlib.sha256(data).hexdigest() != entry["sha256"]:
            raise ValueError(f"Artifact integrity mismatch: {name}")
    with (target / "data.jsonl").open(encoding="utf-8") as handle:
        rows = [json.loads(line) for line in handle if line.strip()]
    stored = json.loads((target / "quality_report.json").read_text(encoding="utf-8"))
    quality = audit_rows(rows, key_fields=tuple(stored["key_fields"]),
                         required_fields=tuple(stored["required_fields"]))
    if quality != stored or len(rows) != manifest["row_count"]:
        raise ValueError("Audit report or manifest row count disagrees with JSONL")
    with (target / "data.csv").open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != quality["fields"]:
            raise ValueError("CSV fields disagree with JSONL")
        expected_csv = [{k: str(_csv_value(v)) for k, v in row.items()} for row in rows]
        if list(reader) != expected_csv:
            raise ValueError("CSV rows disagree with JSONL")
    meta = json.loads((target / "collection_metadata.json").read_text(encoding="utf-8"))
    if meta.get("expected_total_rows", len(rows)) != len(rows):
        raise ValueError("API total-count does not match verified row count")
    return {"status": "PASS", "quality_status": quality["status"],
            "row_count": len(rows), "files_hashed": len(names)}
