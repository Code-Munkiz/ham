"""Guards for native workspace and artifact directory confinement."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.ham.build_materialization import _confined_artifact_dir
from src.ham.hermes_workspace_builder import _confined_storage_path, _isolated_workspace_dir


def test_confined_storage_path_rejects_parent_segments(tmp_path: Path) -> None:
    base = tmp_path / "roots"
    base.mkdir()
    with pytest.raises(ValueError, match="storage_path_outside_root"):
        _confined_storage_path(base, "..", "escape", "job1")


def test_isolated_workspace_dir_stays_under_configured_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "native-workspaces"
    monkeypatch.setenv("HAM_HERMES_NATIVE_WORKSPACE_ROOT", str(root))
    outside = tmp_path / "outside"
    outside.mkdir()
    with pytest.raises(ValueError):
        _isolated_workspace_dir(
            workspace_id="..",
            project_id="outside",
            import_job_id="job1",
        )


def test_confined_artifact_dir_rejects_escape(tmp_path: Path) -> None:
    base = tmp_path / "artifacts"
    base.mkdir()
    with pytest.raises(ValueError, match="artifact_path_outside_root"):
        _confined_artifact_dir(base, "ws", "../../etc")