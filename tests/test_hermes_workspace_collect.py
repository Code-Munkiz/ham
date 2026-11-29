"""Regression tests for native Hermes workspace file collection."""

from __future__ import annotations

from pathlib import Path

from src.ham.hermes_workspace_execution import collect_workspace_files


def test_collect_workspace_files_skips_symlink_outside_root(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    outside = tmp_path / "outside_secret.txt"
    outside.write_text("OUTSIDE_SECRET", encoding="utf-8")
    (workspace / "escape").symlink_to(outside)
    (workspace / "inside.txt").write_text("inside ok", encoding="utf-8")

    collected = collect_workspace_files(workspace)

    assert "inside.txt" in collected
    assert collected["inside.txt"] == "inside ok"
    assert "escape" not in collected
    assert "outside_secret.txt" not in collected