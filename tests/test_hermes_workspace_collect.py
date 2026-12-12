"""Security and correctness tests for native workspace file collection."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from src.ham.hermes_workspace_execution import collect_workspace_files


def test_collect_workspace_files_skips_symlinks_resolving_outside(tmp_path: Path) -> None:
    workspace = tmp_path / "ws"
    workspace.mkdir()
    (workspace / "legit.txt").write_text("ok", encoding="utf-8")
    outside = tmp_path / "secret.txt"
    outside.write_text("SECRET", encoding="utf-8")
    link = workspace / "leak"
    try:
        link.symlink_to(outside, target_is_directory=False)
    except OSError:
        pytest.skip("symlinks not supported on this platform")

    collected = collect_workspace_files(workspace)
    assert collected == {"legit.txt": "ok"}
    assert "SECRET" not in "".join(collected.values())


@pytest.mark.skipif(sys.platform == "win32", reason="posix-only symlink layout")
def test_collect_workspace_files_allows_in_workspace_symlink_target(tmp_path: Path) -> None:
    workspace = tmp_path / "ws2"
    inner = workspace / "inner"
    inner.mkdir(parents=True)
    target = inner / "real.txt"
    target.write_text("inside", encoding="utf-8")
    link = workspace / "alias"
    try:
        link.symlink_to(target, target_is_directory=False)
    except OSError:
        pytest.skip("symlinks not supported")

    collected = collect_workspace_files(workspace)
    assert collected.get("inner/real.txt") == "inside"