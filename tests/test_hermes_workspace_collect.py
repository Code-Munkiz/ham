"""Regression tests for native workspace file collection boundaries."""

from __future__ import annotations

from pathlib import Path

from src.ham.hermes_workspace_execution import collect_workspace_files


def test_collect_workspace_files_skips_symlink_outside_root(tmp_path: Path) -> None:
    workspace = tmp_path / "ws"
    workspace.mkdir()
    secret = tmp_path / "secret.txt"
    secret.write_text("OUTSIDE_SECRET", encoding="utf-8")
    (workspace / "leak.ts").symlink_to(secret)

    collected = collect_workspace_files(workspace)

    assert "leak.ts" not in collected
    assert "OUTSIDE_SECRET" not in "".join(collected.values())


def test_collect_workspace_files_includes_normal_files(tmp_path: Path) -> None:
    workspace = tmp_path / "ws"
    src = workspace / "src"
    src.mkdir(parents=True)
    (src / "App.tsx").write_text("export default function App() { return null; }\n", encoding="utf-8")

    collected = collect_workspace_files(workspace)

    assert collected.get("src/App.tsx", "").startswith("export default")