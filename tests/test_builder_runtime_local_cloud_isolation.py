"""Local preview runtime must not reuse or clear active cloud runtime sessions."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from src.persistence.builder_runtime_store import BuilderRuntimeStore, RuntimeSession
from src.persistence.firestore_builder_runtime_store import FirestoreBuilderRuntimeStore


class _FakeDocSnap:
    def __init__(self, data: dict[str, Any] | None, *, doc_id: str = "") -> None:
        self._data = data
        self.id = doc_id

    def to_dict(self) -> dict[str, Any]:
        return dict(self._data) if self._data is not None else {}


class _FakeDocRef:
    def __init__(self, bag: dict[str, dict[str, Any]], doc_id: str) -> None:
        self._bag = bag
        self._id = doc_id

    def set(self, payload: dict[str, Any]) -> None:
        self._bag[self._id] = dict(payload)


class _FakeCollection:
    def __init__(self, bag: dict[str, dict[str, Any]]) -> None:
        self._bag = bag

    def document(self, doc_id: str) -> _FakeDocRef:
        return _FakeDocRef(self._bag, doc_id)

    def stream(self):
        for doc_id, data in list(self._bag.items()):
            yield _FakeDocSnap(dict(data), doc_id=doc_id)


class _FakeFirestoreClient:
    def __init__(self) -> None:
        self.tree: dict[str, dict[str, dict[str, Any]]] = {}

    def collection(self, name: str) -> _FakeCollection:
        return _FakeCollection(self.tree.setdefault(name, {}))


def _firestore_runtime_store(client: _FakeFirestoreClient) -> FirestoreBuilderRuntimeStore:
    return FirestoreBuilderRuntimeStore(
        client=client,
        sessions_collection="builder_runtime_sessions_test",
        preview_endpoints_collection="builder_preview_endpoints_test",
    )


def test_upsert_local_runtime_does_not_mutate_active_cloud_session(tmp_path: Path) -> None:
    store = BuilderRuntimeStore(store_path=tmp_path / "builder_runtime.json")
    cloud = store.request_cloud_runtime_session(
        workspace_id="ws_mix",
        project_id="proj_mix",
        source_snapshot_id="ssnp_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    )
    cloud.status = "provisioning"
    store.upsert_runtime_session(cloud)

    local = store.upsert_local_runtime_session(
        workspace_id="ws_mix",
        project_id="proj_mix",
        source_snapshot_id="ssnp_bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
        message="Local preview connected.",
    )

    assert local.mode == "local"
    assert local.id != cloud.id

    reloaded_cloud = next(
        r
        for r in store.list_runtime_sessions(workspace_id="ws_mix", project_id="proj_mix")
        if r.id == cloud.id
    )
    assert reloaded_cloud.mode == "cloud"
    assert reloaded_cloud.status == "provisioning"


def test_clear_local_preview_leaves_cloud_runtime_untouched(tmp_path: Path) -> None:
    store = BuilderRuntimeStore(store_path=tmp_path / "builder_runtime.json")
    cloud = store.upsert_runtime_session(
        RuntimeSession(
            workspace_id="ws_clr",
            project_id="proj_clr",
            mode="cloud",
            status="running",
        )
    )
    store.upsert_local_runtime_session(
        workspace_id="ws_clr",
        project_id="proj_clr",
        source_snapshot_id=None,
    )
    stopped, _endpoint = store.clear_local_preview(workspace_id="ws_clr", project_id="proj_clr")

    assert stopped is not None
    assert stopped.mode == "local"
    assert stopped.status == "stopped"

    reloaded_cloud = next(
        r
        for r in store.list_runtime_sessions(workspace_id="ws_clr", project_id="proj_clr")
        if r.id == cloud.id
    )
    assert reloaded_cloud.mode == "cloud"
    assert reloaded_cloud.status == "running"


def test_firestore_upsert_local_runtime_does_not_mutate_cloud_session() -> None:
    store = _firestore_runtime_store(_FakeFirestoreClient())
    cloud = store.request_cloud_runtime_session(
        workspace_id="ws_fs",
        project_id="proj_fs",
        source_snapshot_id="ssnp_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    )
    cloud.status = "running"
    store.upsert_runtime_session(cloud)

    local = store.upsert_local_runtime_session(
        workspace_id="ws_fs",
        project_id="proj_fs",
        source_snapshot_id=None,
    )
    assert local.mode == "local"
    assert local.id != cloud.id

    active_cloud = store.get_active_runtime_session(workspace_id="ws_fs", project_id="proj_fs")
    assert active_cloud is not None
    assert active_cloud.id == cloud.id
    assert active_cloud.mode == "cloud"