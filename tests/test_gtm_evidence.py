from __future__ import annotations

import json
from pathlib import Path

import pytest

from raven.gtm.evidence import EvidenceNotFoundError, EvidenceValidationError, GtmEvidenceStore


def _write_manifest(root: Path, screenshots: list[dict]) -> None:
    root.mkdir(parents=True, exist_ok=True)
    (root / "manifest.json").write_text(
        json.dumps({"schema_version": 1, "screenshots": screenshots}),
        encoding="utf-8",
    )


def _screenshot(**overrides) -> dict:
    return {
        "id": "entry",
        "title": "Raven Web receives the goal",
        "caption": "The user starts from Raven Web.",
        "scenario": "entry",
        "filename": "entry.png",
        "mission_id": "mission_123",
        "source_url": "http://127.0.0.1:30154/",
        "captured_at": "2026-07-25T12:00:00+00:00",
        "order": 1,
        **overrides,
    }


def test_evidence_store_lists_and_reads_assets(tmp_path: Path) -> None:
    _write_manifest(tmp_path, [_screenshot()])
    (tmp_path / "entry.png").write_bytes(b"png-data")
    store = GtmEvidenceStore(tmp_path)

    screenshots = store.list()
    screenshot, content, content_type = store.get("entry")

    assert [item.id for item in screenshots] == ["entry"]
    assert screenshot.mission_id == "mission_123"
    assert content == b"png-data"
    assert content_type == "image/png"


def test_evidence_store_rejects_directory_escape(tmp_path: Path) -> None:
    _write_manifest(tmp_path, [_screenshot(filename="../secret.png")])

    with pytest.raises(EvidenceValidationError, match="must not contain directories"):
        GtmEvidenceStore(tmp_path).list()


def test_evidence_store_rejects_unsupported_asset_type(tmp_path: Path) -> None:
    _write_manifest(tmp_path, [_screenshot(filename="entry.svg")])

    with pytest.raises(EvidenceValidationError, match="not supported"):
        GtmEvidenceStore(tmp_path).list()


def test_evidence_store_reports_missing_asset(tmp_path: Path) -> None:
    _write_manifest(tmp_path, [_screenshot()])

    with pytest.raises(EvidenceNotFoundError):
        GtmEvidenceStore(tmp_path).get("entry")
