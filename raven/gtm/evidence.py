"""Read-only local screenshot evidence for GTM Mission proof pages."""

from __future__ import annotations

import json
import mimetypes
import os
from pathlib import Path
from typing import Literal

from pydantic import Field

from raven.config.paths import get_runtime_subdir
from raven.gtm.models import StrictModel

_ALLOWED_SUFFIXES = {".jpeg", ".jpg", ".png", ".webp"}
_MAX_ASSET_BYTES = 5 * 1024 * 1024


class EvidenceScreenshot(StrictModel):
    id: str
    title: str
    caption: str
    scenario: Literal["entry", "creation", "execution", "recovery", "delivery", "evaluation"]
    filename: str
    mission_id: str | None = None
    source_url: str | None = None
    captured_at: str
    order: int = Field(default=0, ge=0)


class EvidenceNotFoundError(KeyError):
    pass


class EvidenceValidationError(ValueError):
    pass


class GtmEvidenceStore:
    def __init__(self, root: Path | None = None) -> None:
        self.root = root or self._default_root()
        self.manifest_path = self.root / "manifest.json"

    @staticmethod
    def _default_root() -> Path:
        if override := os.environ.get("RAVEN_GTM_EVIDENCE_DIR"):
            return Path(override).expanduser()
        if mission_store := os.environ.get("RAVEN_GTM_STORE"):
            return Path(mission_store).expanduser().parent / "evidence"
        if raven_home := os.environ.get("RAVEN_HOME"):
            return Path(raven_home).expanduser() / "gtm" / "evidence"
        return get_runtime_subdir("gtm") / "evidence"

    def list(self) -> list[EvidenceScreenshot]:
        if not self.manifest_path.exists():
            return []
        try:
            payload = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise EvidenceValidationError("GTM evidence manifest is unreadable") from exc
        items = payload.get("screenshots", [])
        if not isinstance(items, list):
            raise EvidenceValidationError("GTM evidence manifest screenshots must be a list")
        screenshots = [EvidenceScreenshot.model_validate(item) for item in items]
        for screenshot in screenshots:
            self._asset_path(screenshot.filename)
        return sorted(screenshots, key=lambda item: (item.order, item.captured_at, item.id))

    def get(self, evidence_id: str) -> tuple[EvidenceScreenshot, bytes, str]:
        screenshot = next((item for item in self.list() if item.id == evidence_id), None)
        if screenshot is None:
            raise EvidenceNotFoundError(evidence_id)
        path = self._asset_path(screenshot.filename)
        if not path.exists() or not path.is_file():
            raise EvidenceNotFoundError(evidence_id)
        size = path.stat().st_size
        if size > _MAX_ASSET_BYTES:
            raise EvidenceValidationError(f"GTM evidence asset exceeds {_MAX_ASSET_BYTES} bytes")
        content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        return screenshot, path.read_bytes(), content_type

    def _asset_path(self, filename: str) -> Path:
        if Path(filename).name != filename:
            raise EvidenceValidationError("GTM evidence filenames must not contain directories")
        if Path(filename).suffix.lower() not in _ALLOWED_SUFFIXES:
            raise EvidenceValidationError("GTM evidence asset type is not supported")
        root = self.root.resolve()
        path = (self.root / filename).resolve()
        if path.parent != root:
            raise EvidenceValidationError("GTM evidence asset escaped the evidence directory")
        return path


__all__ = [
    "EvidenceNotFoundError",
    "EvidenceScreenshot",
    "EvidenceValidationError",
    "GtmEvidenceStore",
]
