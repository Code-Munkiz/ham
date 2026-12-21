"""Hermes native workspace execution — filesystem collection safety."""

from __future__ import annotations

from pathlib import Path

from src.ham.hermes_workspace_execution import collect_workspace_files


def test_collect_workspace_files_skips_symlink_outside_root(tmp_path: Path) -> None:
    workspace = tmp_path / "ws"
    workspace.mkdir()
    (workspace / "src").mkdir()
    (workspace / "src" / "App.tsx").write_text("export default function App() { return null; }\n")

    outside = tmp_path / "outside-secret.txt"
    outside.write_text("OPENROUTER_API_KEY=super-secret\n", encoding="utf-8")
    (workspace / "leak.txt").symlink_to(outside)

    collected = collect_workspace_files(workspace)
    assert "src/App.tsx" in collected
    assert "leak.txt" not in collected
    assert "super-secret" not in "".join(collected.values())


def test_collect_workspace_files_allows_symlink_inside_root(tmp_path: Path) -> None:
    workspace = tmp_path / "ws"
    workspace.mkdir()
    real = workspace / "real.txt"
    real.write_text("hello", encoding="utf-8")
    (workspace / "link.txt").symlink_to(real)

    collected = collect_workspace_files(workspace)
    assert collected.get("link.txt") == "hello"