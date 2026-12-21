"""Regression: native Hermes workspace dirs must not escape the configured root."""

from __future__ import annotations

import pytest

from src.ham.hermes_workspace_builder import _isolated_workspace_dir


def test_isolated_workspace_dir_stays_under_root(tmp_path, monkeypatch) -> None:
    root = tmp_path / "native-workspaces"
    monkeypatch.setenv("HAM_HERMES_NATIVE_WORKSPACE_ROOT", str(root))
    path = _isolated_workspace_dir(
        workspace_id="ws_abcdefgh",
        project_id="project.demo-abc123",
        import_job_id="ijob_deadbeefcafe",
    )
    assert path.is_relative_to(root.resolve())


def test_isolated_workspace_dir_rejects_path_traversal_in_project_id(
    tmp_path, monkeypatch
) -> None:
    root = tmp_path / "native-workspaces"
    monkeypatch.setenv("HAM_HERMES_NATIVE_WORKSPACE_ROOT", str(root))
    with pytest.raises(ValueError, match="project_id"):
        _isolated_workspace_dir(
            workspace_id="ws_abcdefgh",
            project_id="../../tmp/evil",
            import_job_id="ijob_deadbeefcafe",
        )