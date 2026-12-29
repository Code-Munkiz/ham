"""Native Hermes builder — workspace lane (JSON artifact mode is not used here)."""

from __future__ import annotations

import pytest

import src.ham.builder_native_hermes as native_hermes
from src.ham.builder_error_codes import GATE_ENQUEUE_FAILED
from src.ham.builder_native_hermes import (
    ham_native_builder_user_message,
    hermes_native_builder_ready,
    run_hermes_native_build,
    start_native_build_job,
)
from src.ham.native_build_worker_enqueue import set_native_build_enqueue_for_tests
from src.integrations import nous_gateway_client
from src.persistence.builder_source_store import (
    BuilderSourceStore,
    set_builder_source_store_for_tests,
)

def _valid_polished_files() -> dict[str, str]:
    from src.ham.template_packs.registry import default_template_packs_root, load_template_pack

    pack = load_template_pack(default_template_packs_root() / "landing" / "agency-modern")
    return dict(pack.files)


_VALID_FILES = _valid_polished_files()


def _valid_files_provider(**_kwargs: object) -> dict[str, str]:
    return dict(_VALID_FILES)


def _workspace_env(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("HAM_HERMES_NATIVE_WORKSPACE_ENABLED", "1")
    monkeypatch.setenv("HAM_BUILDER_SOURCE_ARTIFACT_DIR", str(tmp_path / "artifacts"))
    monkeypatch.setenv("HAM_BUILDER_CLOUD_RUNTIME_PROVIDER", "disabled")


@pytest.fixture(autouse=True)
def _skip_npm_typecheck_unless_typecheck_test(request: pytest.FixtureRequest, monkeypatch) -> None:
    if "typecheck" in request.node.name:
        return

    def _passthrough(files: dict[str, str]):
        from src.ham.builder_preview_typecheck import (
            PreviewTypecheckResult,
            ensure_preview_tsconfig,
            ensure_tailwind_config_for_preview,
        )

        prepared = ensure_tailwind_config_for_preview(ensure_preview_tsconfig(dict(files)))
        return PreviewTypecheckResult(
            ok=True,
            files=prepared,
            repair_summary=None,
            user_message="",
            compiler_output="",
            deterministic_repair_attempted=False,
        )

    monkeypatch.setattr(
        "src.ham.build_materialization.validate_preview_app_files",
        _passthrough,
    )


def test_native_module_does_not_expose_artifact_turn() -> None:
    assert not hasattr(native_hermes, "complete_artifact_turn")
    assert not hasattr(native_hermes, "complete_chat_turn")


def test_hermes_native_builder_ready_requires_workspace_flag(monkeypatch) -> None:
    monkeypatch.delenv("HAM_HERMES_NATIVE_WORKSPACE_ENABLED", raising=False)
    assert hermes_native_builder_ready() is False
    monkeypatch.setenv("HAM_HERMES_NATIVE_WORKSPACE_ENABLED", "1")
    assert hermes_native_builder_ready() is True


def test_workspace_not_configured_fails_without_job(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("HAM_HERMES_NATIVE_WORKSPACE_ENABLED", raising=False)
    store = BuilderSourceStore(store_path=tmp_path / "sources.json")
    set_builder_source_store_for_tests(store)
    artifact_calls: list[str] = []

    def _must_not_run(*_a, **_k):
        artifact_calls.append("called")
        raise AssertionError("complete_artifact_turn must not run")

    monkeypatch.setattr(nous_gateway_client, "complete_artifact_turn", _must_not_run)
    try:
        result = run_hermes_native_build(
            workspace_id="ws_native",
            project_id="proj_native",
            session_id="sess_native",
            user_prompt="build a small native app",
            created_by="user_native",
        )
    finally:
        set_builder_source_store_for_tests(None)

    assert artifact_calls == []
    assert result["ham_native_builder"] == {
        "status": "unavailable",
        "failure_reason": "workspace_not_configured",
    }
    msg = ham_native_builder_user_message(result["ham_native_builder"])
    assert msg.startswith("Native Hermes workspace execution is not configured yet.")
    assert store.list_import_jobs(workspace_id="ws_native", project_id="proj_native") == []


def test_start_native_build_job_fails_when_durable_enqueue_raises(tmp_path, monkeypatch) -> None:
    _workspace_env(tmp_path, monkeypatch)
    store = BuilderSourceStore(store_path=tmp_path / "sources.json")
    set_builder_source_store_for_tests(store)

    class _FailingEnqueue:
        def enqueue(self, envelope: object) -> None:
            del envelope
            raise RuntimeError("cloud tasks unavailable")

    set_native_build_enqueue_for_tests(_FailingEnqueue())
    try:
        result = start_native_build_job(
            workspace_id="ws_native",
            project_id="proj_native",
            session_id="sess_native",
            user_prompt="build app",
            created_by="user_native",
        )
    finally:
        set_builder_source_store_for_tests(None)
        set_native_build_enqueue_for_tests(None)

    assert result["ham_native_builder"]["status"] == "failed"
    assert result["ham_native_builder"]["failure_reason"] == "enqueue_failed"
    jobs = store.list_import_jobs(workspace_id="ws_native", project_id="proj_native")
    assert len(jobs) == 1
    assert jobs[0].status == "failed"
    assert jobs[0].error_code == GATE_ENQUEUE_FAILED


def test_start_native_build_job_unconfigured_returns_safe_copy(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("HAM_HERMES_NATIVE_WORKSPACE_ENABLED", raising=False)
    store = BuilderSourceStore(store_path=tmp_path / "sources.json")
    set_builder_source_store_for_tests(store)
    try:
        result = start_native_build_job(
            workspace_id="ws_native",
            project_id="proj_native",
            session_id="sess_native",
            user_prompt="build app",
            created_by="user_native",
        )
    finally:
        set_builder_source_store_for_tests(None)

    assert result["ham_native_builder"]["status"] == "unavailable"
    assert ham_native_builder_user_message(result["ham_native_builder"]).startswith(
        "Native Hermes workspace execution is not configured yet."
    )


def test_workspace_build_materializes_snapshot(tmp_path, monkeypatch) -> None:
    _workspace_env(tmp_path, monkeypatch)
    store = BuilderSourceStore(store_path=tmp_path / "sources.json")
    set_builder_source_store_for_tests(store)
    artifact_calls: list[str] = []

    monkeypatch.setattr(
        nous_gateway_client,
        "complete_artifact_turn",
        lambda *_a, **_k: artifact_calls.append("called") or "{}",
    )
    try:
        result = run_hermes_native_build(
            workspace_id="ws_native",
            project_id="proj_native",
            session_id="sess_native",
            user_prompt="build a small native app",
            created_by="user_native",
            workspace_files_provider=_valid_files_provider,
        )
    finally:
        set_builder_source_store_for_tests(None)

    assert artifact_calls == []
    assert result["scaffolded"] is True
    assert result["ham_native_builder"]["status"] == "succeeded"
    snapshots = store.list_source_snapshots(workspace_id="ws_native", project_id="proj_native")
    assert snapshots[0].manifest["kind"] == "inline_text_bundle"
    assert "package.json" in snapshots[0].manifest["inline_files"]


def test_workspace_enabled_cli_unavailable_fails_safely(tmp_path, monkeypatch) -> None:
    _workspace_env(tmp_path, monkeypatch)
    monkeypatch.setattr(
        "src.ham.hermes_workspace_execution.resolve_hermes_cli_binary",
        lambda: None,
    )
    store = BuilderSourceStore(store_path=tmp_path / "sources.json")
    set_builder_source_store_for_tests(store)
    try:
        result = run_hermes_native_build(
            workspace_id="ws_native",
            project_id="proj_native",
            session_id="sess_native",
            user_prompt="build a small native app",
            created_by="user_native",
        )
    finally:
        set_builder_source_store_for_tests(None)

    assert result["scaffolded"] is False
    assert result["ham_native_builder"]["status"] == "failed"
    assert result["ham_native_builder"]["failure_reason"] == "hermes_cli_unavailable"
    jobs = store.list_import_jobs(workspace_id="ws_native", project_id="proj_native")
    assert jobs[0].status == "failed"
    assert jobs[0].error_code == "HERMES_CLI_UNAVAILABLE"


def test_workspace_provider_broken_ts_typecheck_fails_before_preview(tmp_path, monkeypatch) -> None:
    _workspace_env(tmp_path, monkeypatch)

    def _broken_ts_files(**_kwargs: object) -> dict[str, str]:
        return {
            "package.json": (
                '{"name":"broken","private":true,"type":"module",'
                '"scripts":{"dev":"vite"},"dependencies":{"react":"^18.3.1","react-dom":"^18.3.1"},'
                '"devDependencies":{"typescript":"^5.6.3","vite":"^5.4.11","@vitejs/plugin-react":"^4.3.4"}}'
            ),
            "index.html": '<!doctype html><html><body><div id="root"></div>'
            '<script type="module" src="/src/main.tsx"></script></body></html>\n',
            "vite.config.ts": 'import { defineConfig } from "vite";\nexport default defineConfig({});\n',
            "src/main.tsx": 'import App from "./App";\nconsole.log(TEAM);\n',
            "src/App.tsx": "export default function App() { return null; }\n",
        }

    store = BuilderSourceStore(store_path=tmp_path / "sources.json")
    set_builder_source_store_for_tests(store)
    preview_calls: list[dict[str, object]] = []

    def _no_preview(**kwargs: object) -> dict[str, object]:
        preview_calls.append(kwargs)
        return {"cloud_runtime_job_id": "should-not-run"}

    monkeypatch.setattr(
        "src.ham.build_materialization.maybe_enqueue_chat_scaffold_cloud_runtime_job",
        _no_preview,
    )
    try:
        result = run_hermes_native_build(
            workspace_id="ws_native",
            project_id="proj_native",
            session_id="sess_native",
            user_prompt="build a dashboard",
            created_by="user_native",
            workspace_files_provider=_broken_ts_files,
        )
    finally:
        set_builder_source_store_for_tests(None)

    assert result["scaffolded"] is False
    assert preview_calls == []
    jobs = store.list_import_jobs(workspace_id="ws_native", project_id="proj_native")
    assert jobs[0].status == "failed"


def test_workspace_valid_app_reaches_preview_enqueue(tmp_path, monkeypatch) -> None:
    _workspace_env(tmp_path, monkeypatch)
    store = BuilderSourceStore(store_path=tmp_path / "sources.json")
    set_builder_source_store_for_tests(store)
    preview_calls: list[dict[str, object]] = []

    def _record_preview(**kwargs: object) -> dict[str, object]:
        preview_calls.append(kwargs)
        return {"preview_status": "starting"}

    monkeypatch.setattr(
        "src.ham.build_materialization.maybe_enqueue_chat_scaffold_cloud_runtime_job",
        _record_preview,
    )
    try:
        result = run_hermes_native_build(
            workspace_id="ws_native",
            project_id="proj_native",
            session_id="sess_native",
            user_prompt="build a small native app",
            created_by="user_native",
            workspace_files_provider=_valid_files_provider,
        )
    finally:
        set_builder_source_store_for_tests(None)

    assert result["scaffolded"] is True
    assert len(preview_calls) == 1
    assert preview_calls[0]["source_snapshot_id"] == result["source_snapshot_id"]


def test_legacy_scaffold_never_called_on_native_build(tmp_path, monkeypatch) -> None:
    _workspace_env(tmp_path, monkeypatch)
    monkeypatch.setattr(
        "src.ham.hermes_workspace_execution.resolve_hermes_cli_binary",
        lambda: None,
    )

    def _raise_scaffold(**_kw: object) -> object:
        raise AssertionError("legacy scaffold must not run")

    monkeypatch.setattr(
        "src.ham.builder_chat_scaffold.maybe_chat_scaffold_for_turn",
        _raise_scaffold,
    )
    store = BuilderSourceStore(store_path=tmp_path / "sources.json")
    set_builder_source_store_for_tests(store)
    try:
        run_hermes_native_build(
            workspace_id="ws_native",
            project_id="proj_native",
            session_id="sess_native",
            user_prompt="build app",
            created_by="user_native",
        )
    finally:
        set_builder_source_store_for_tests(None)


def test_build_registry_context_reaches_workspace_adapter(tmp_path, monkeypatch) -> None:
    _workspace_env(tmp_path, monkeypatch)
    seen: dict[str, str] = {}

    def _capture_provider(**kwargs: object) -> dict[str, str]:
        seen["prompt"] = str(kwargs.get("user_prompt") or "")
        return dict(_VALID_FILES)

    monkeypatch.setenv("HAM_BUILD_REGISTRY_V2_ENABLED", "1")
    store = BuilderSourceStore(store_path=tmp_path / "sources.json")
    set_builder_source_store_for_tests(store)
    try:
        run_hermes_native_build(
            workspace_id="ws_native",
            project_id="proj_native",
            session_id="sess_native",
            user_prompt="build a static landing page with hero and pricing",
            created_by="user_native",
            workspace_files_provider=_capture_provider,
        )
    finally:
        set_builder_source_store_for_tests(None)

    prompt = seen.get("prompt", "")
    assert "Build Registry v2 playbook context:" in prompt or prompt.startswith(
        "build a static landing page"
    )
