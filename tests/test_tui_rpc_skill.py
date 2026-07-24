"""Tests for the ``skill.install`` RPC handler.

The handler wraps :class:`raven.skill_hub.SkillHubClient` — network and
filesystem are faked by monkeypatching the client class, so no real hub is
hit and the user config is sandboxed via a redirected ``Path.home()``.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from raven.skill_hub import SkillHubError
from raven.tui_rpc.errors import (
    ConfigValidationError,
    NotSupportedInV01Error,
    SkillNotFoundError,
)
from raven.tui_rpc.methods.skill import skill_install


@pytest.fixture
def fake_home(monkeypatch, tmp_path) -> Path:
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    return tmp_path


def _write_config(home: Path, payload: dict) -> None:
    cfg_dir = home / ".raven"
    cfg_dir.mkdir(exist_ok=True)
    (cfg_dir / "config.json").write_text(json.dumps(payload), encoding="utf-8")


def _hub_config(endpoint: str | None) -> dict:
    return {"skillForge": {"router": {"hub": {"endpoint": endpoint}}}}


class _FakeClient:
    """Records constructor kwargs and serves a canned install result."""

    last_kwargs: dict = {}
    install_result: dict = {}
    install_error: Exception | None = None
    closed = False

    def __init__(self, endpoint, **kwargs):
        type(self).last_kwargs = {"endpoint": endpoint, **kwargs}
        type(self).closed = False

    async def install(self, skill_id, **_kwargs):
        if type(self).install_error is not None:
            raise type(self).install_error
        return {**type(self).install_result, "skill_md": "body"}

    async def aclose(self):
        type(self).closed = True


@pytest.fixture
def fake_client(monkeypatch):
    _FakeClient.install_result = {
        "slug": "acme_tools_pytest",
        "version": "v0",
        "dir": "/tmp/skills/hub/acme_tools_pytest@v0/pytest",
        "scripts_dir": None,
    }
    _FakeClient.install_error = None
    monkeypatch.setattr("raven.skill_hub.SkillHubClient", _FakeClient)
    return _FakeClient


@pytest.mark.asyncio
async def test_install_returns_slug_version_dir(fake_home, fake_client):
    _write_config(fake_home, _hub_config("https://hub.example"))

    result = await skill_install({"id": "abc-123"})

    assert result == {
        "slug": "acme_tools_pytest",
        "version": "v0",
        "dir": "/tmp/skills/hub/acme_tools_pytest@v0/pytest",
    }
    assert fake_client.closed is True


@pytest.mark.asyncio
async def test_install_targets_workspace_skill_tree(fake_home, fake_client):
    _write_config(fake_home, _hub_config("https://hub.example"))

    await skill_install({"id": "abc-123"})

    cache_dir = fake_client.last_kwargs["cache_dir"]
    assert Path(cache_dir).parts[-2:] == ("skills", "hub")


@pytest.mark.asyncio
async def test_install_raises_floor_timeout(fake_home, fake_client):
    _write_config(fake_home, _hub_config("https://hub.example"))

    await skill_install({"id": "abc-123"})

    assert fake_client.last_kwargs["timeout_s"] >= 30.0


@pytest.mark.asyncio
@pytest.mark.parametrize("params", [{}, {"id": ""}, {"id": 42}, "not-a-dict"])
async def test_install_rejects_bad_params(fake_home, fake_client, params):
    _write_config(fake_home, _hub_config("https://hub.example"))

    with pytest.raises(ConfigValidationError):
        await skill_install(params)


@pytest.mark.asyncio
async def test_install_without_hub_endpoint_is_not_supported(fake_home, fake_client):
    _write_config(fake_home, _hub_config(None))

    with pytest.raises(NotSupportedInV01Error):
        await skill_install({"id": "abc-123"})


@pytest.mark.asyncio
async def test_install_maps_hub_error_to_skill_not_found(fake_home, fake_client):
    _write_config(fake_home, _hub_config("https://hub.example"))
    fake_client.install_error = SkillHubError("hub error='not_found' status=60001")

    with pytest.raises(SkillNotFoundError):
        await skill_install({"id": "missing"})
    assert fake_client.closed is True
