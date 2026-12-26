"""Tests for Hermes native workspace file collection."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from src.ham.hermes_workspace_execution import collect_workspace_files


@pytest.mark.skipif(sys.platform == "win32", reason="posix symlink test")
def test_collect_workspace_files_skips_symlink_outside_root(tmp_path: Path) -> None:
    root = tmp_path / "ws"
    root.mkdir()
    secret = tmp_path / "secret.txt"
    secret.write_text("HOST_SECRET", encoding="utf-8")
    link = root / "src" / "leak.ts"
    link.parent.mkdir(parents=True)
    try:
        link.symlink_to(secret)
    except OSError:
        pytest.skip("symlink not supported")
    (root / "src" / "App.tsx").write_text("export default function App() { return null; }\n")

    collected = collect_workspace_files(root)
    assert "src/leak.ts" not in collected
    assert "HOST_SECRET" not in "".join(collected.values())
    assert "src/App.tsx" in collected