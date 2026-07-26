"""Cross-process mission persistence for GTM control-plane clients."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Callable

from raven.config.paths import get_runtime_subdir
from raven.gtm.models import GtmMission, utc_now
from raven.utils.portable_lock import file_lock


class MissionNotFoundError(KeyError):
    pass


class MissionHasRunningWorkItemsError(RuntimeError):
    pass


class GtmMissionStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or self._default_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock_path = self.path.with_suffix(self.path.suffix + ".lock")

    @staticmethod
    def _default_path() -> Path:
        if override := os.environ.get("RAVEN_GTM_STORE"):
            return Path(override).expanduser()
        if raven_home := os.environ.get("RAVEN_HOME"):
            return Path(raven_home).expanduser() / "gtm" / "missions.json"
        return get_runtime_subdir("gtm") / "missions.json"

    def list(self) -> list[GtmMission]:
        return sorted(self._load(), key=lambda mission: mission.updated_at, reverse=True)

    def get(self, mission_id: str) -> GtmMission:
        for mission in self._load():
            if mission.id == mission_id:
                return mission
        raise MissionNotFoundError(mission_id)

    def create(self, mission: GtmMission) -> GtmMission:
        def add(missions: list[GtmMission]) -> tuple[list[GtmMission], GtmMission]:
            if any(existing.id == mission.id for existing in missions):
                raise ValueError(f"mission already exists: {mission.id}")
            missions.append(mission)
            return missions, mission

        return self._update(add)

    def mutate(self, mission_id: str, fn: Callable[[GtmMission], GtmMission]) -> GtmMission:
        def change(missions: list[GtmMission]) -> tuple[list[GtmMission], GtmMission]:
            for index, mission in enumerate(missions):
                if mission.id != mission_id:
                    continue
                updated = fn(mission.model_copy(deep=True))
                updated.updated_at = utc_now()
                missions[index] = updated
                return missions, updated
            raise MissionNotFoundError(mission_id)

        return self._update(change)

    def clear(self) -> None:
        with file_lock(self.lock_path):
            if self.path.exists():
                self.path.unlink()

    def _load(self) -> list[GtmMission]:
        if not self.path.exists():
            return []
        payload = json.loads(self.path.read_text(encoding="utf-8"))
        return [GtmMission.model_validate(item) for item in payload.get("missions", [])]

    def _update(
        self,
        fn: Callable[[list[GtmMission]], tuple[list[GtmMission], GtmMission]],
    ) -> GtmMission:
        with file_lock(self.lock_path):
            missions = self._load()
            missions, result = fn(missions)
            payload = {
                "schema_version": 2,
                "missions": [mission.model_dump(mode="json") for mission in missions],
            }
            tmp_path = self.path.with_suffix(self.path.suffix + ".tmp")
            tmp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp_path, self.path)
            return result


__all__ = ["GtmMissionStore", "MissionHasRunningWorkItemsError", "MissionNotFoundError"]
