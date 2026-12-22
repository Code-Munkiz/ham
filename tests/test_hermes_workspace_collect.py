"""Boundary tests for Hermes workspace file collection."""

from __future__ import annotations

from pathlib import Path

from src.ham.hermes_workspace_execution import collect_workspace_files


def test_collect_workspace_files_skips_symlinks_outside_root(tmp_path: Path) -> None:
    workspace = tmp_path / "ws"
    workspace.mkdir()
    secret = tmp_path / "outside-secret.txt"
    secret.write_text("leaked-host-content", encoding="utf-8")
    (workspace / "escape").symlink_to(secret)
    (workspace / "src").mkdir()
    (workspace / "src" / "App.tsx").write_text("export default function App() { return null; }", encoding="utf-8")

    files = collect_workspace_files(workspace)

    assert "src/App.tsx" in files
    assert not any("leaked-host-content" in body for body in files.values())
    assert "escape" not in files