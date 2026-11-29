"""Stage 1 deterministic tests, delivered without execution in implementation turn."""

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from agentforge.api import create_app
from agentforge.config import Settings
from agentforge.provider import FakeProvider
from agentforge.store import Conflict, Stopped, Store
from agentforge.worker import Worker, execution_lock

ISSUE = "https://github.com/zzzy7c/test/issues/1"


def test_api_persistence_and_offline_completion(tmp_path: Path) -> None:
    settings = Settings(tmp_path)
    client = TestClient(create_app(settings))
    first = client.post("/runs", json={"issue_url": ISSUE}).json()["id"]
    second = client.post("/runs", json={"issue_url": ISSUE}).json()["id"]
    assert first != second
    worker = Worker(settings)
    assert worker.tick()
    assert worker.store.get(first).status == "awaiting_approval"
    assert worker.store.get(second).status == "queued"
    restarted = TestClient(create_app(settings))
    assert restarted.get(f"/runs/{first}").json()["status"] == "awaiting_approval"
    assert len(restarted.get(f"/runs/{first}/artifacts").json()) == 4
    assert restarted.post(f"/runs/{first}/resume").status_code == 409
    assert restarted.get("/runs/missing").status_code == 404
    assert restarted.post("/runs", json={"issue_url": "invalid"}).status_code == 422


def test_cancel_at_boundary(tmp_path: Path) -> None:
    settings = Settings(tmp_path)
    worker = Worker(settings)
    run = worker.store.create(ISSUE)
    calls: list[str] = []

    class CancelProvider(FakeProvider):
        def execute(self, node: str, issue_url: str) -> dict[str, Any]:
            calls.append(node)
            worker.store.cancel(run.id)
            return super().execute(node, issue_url)

    worker.provider = CancelProvider()
    worker.tick()
    assert calls == ["planner"]
    assert worker.store.get(run.id).status == "cancelled"
    queued = worker.store.create(ISSUE)
    assert worker.store.cancel(queued.id).status == "cancelled"
    with pytest.raises(Conflict):
        worker.store.resume(queued.id)


def test_crash_boundary_replay_and_lease_fencing(tmp_path: Path) -> None:
    settings = Settings(tmp_path)
    worker = Worker(settings)
    store = worker.store
    run = store.create(ISSUE)
    assert store.claim("dead-worker", 30, 900) == run.id
    assert store.claim("competitor", 30, 900) is None
    result = FakeProvider().execute("planner", ISSUE)
    store.complete_node(run.id, "dead-worker", "planner", result)
    store.complete_node(run.id, "dead-worker", "planner", result)
    with store.transaction() as db:
        db.execute("UPDATE runs SET lease_until=0 WHERE id=?", (run.id,))
    assert store.claim("competitor", 30, 900) is None
    assert store.get(run.id).status == "needs_attention"
    with pytest.raises(Stopped), store.transaction() as db:
        store.guard(db, run.id, "dead-worker")
    store.resume(run.id)
    assert worker.tick()
    assert store.get(run.id).status == "awaiting_approval"
    completed = [e for e in store.events(run.id) if e.kind == "node_completed"]
    assert len(completed) == 4
    assert len(Store(tmp_path / "business.sqlite3").artifacts(run.id)) == 4


def test_live_worker_lock_blocks_competitor(tmp_path: Path) -> None:
    worker = Worker(Settings(tmp_path))
    run = worker.store.create(ISSUE)
    with execution_lock(tmp_path / "worker.lock") as acquired:
        assert acquired
        assert not Worker(Settings(tmp_path)).tick()
        assert worker.store.get(run.id).status == "queued"


def test_checkpoint_resume_skips_completed_node(tmp_path: Path) -> None:
    calls: list[str] = []

    class InterruptedProvider(FakeProvider):
        def execute(self, node: str, issue_url: str) -> dict[str, Any]:
            calls.append(node)
            if node == "coder":
                raise KeyboardInterrupt
            return super().execute(node, issue_url)

    worker = Worker(Settings(tmp_path), InterruptedProvider())
    run = worker.store.create(ISSUE)
    with pytest.raises(KeyboardInterrupt):
        worker.tick()
    assert calls == ["planner", "coder"]
    assert [a.node for a in worker.store.artifacts(run.id)] == ["planner"]
    with worker.store.transaction() as db:
        db.execute("UPDATE runs SET lease_until=0 WHERE id=?", (run.id,))
    replacement = Worker(Settings(tmp_path))
    assert not replacement.tick()
    replacement.store.resume(run.id)
    assert replacement.tick()
    assert replacement.store.get(run.id).status == "awaiting_approval"
    assert len(replacement.store.artifacts(run.id)) == 4
    assert len([e for e in replacement.store.events(run.id) if e.kind == "node_completed"]) == 4
