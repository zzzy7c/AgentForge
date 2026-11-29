import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.sqlite import SqliteSaver

from agentforge.api import create_app
from agentforge.config import Settings
from agentforge.provider import FakeProvider
from agentforge.store import Stopped
from agentforge.worker import Worker

ISSUE = "https://github.com/zzzy7c/test/issues/1"


@pytest.mark.parametrize(
    "mode,expected",
    [
        ("timeout", "task_timeout"),
        ("cancel", "cancelled"),
        ("exception", "node_error"),
        ("lease", "lease_lost"),
    ],
)
def test_safe_error_codes(tmp_path: Path, caplog: Any, mode: str, expected: str) -> None:
    worker = Worker(Settings(tmp_path))
    run = worker.store.create(ISSUE)
    secret = "FAKE_API_KEY_must_never_persist"

    class Provider(FakeProvider):
        def execute(self, node: str, issue_url: str) -> dict[str, Any]:
            if mode == "exception":
                raise RuntimeError(secret)
            with worker.store.transaction() as db:
                if mode == "timeout":
                    db.execute("UPDATE runs SET deadline=0 WHERE id=?", (run.id,))
                elif mode == "lease":
                    db.execute("UPDATE runs SET lease_until=0 WHERE id=?", (run.id,))
            if mode == "cancel":
                worker.store.cancel(run.id)
            return super().execute(node, issue_url)

    worker.provider = Provider()
    worker.tick()
    if mode == "lease":
        assert not worker.tick()  # process has stopped; reconcile expired lease
    result = worker.store.get(run.id)
    assert result.error == expected
    assert (
        TestClient(create_app(Settings(tmp_path))).get(f"/runs/{run.id}").json()["error"]
        == expected
    )
    assert result.status == (
        "cancelled" if mode == "cancel" else "needs_attention" if mode == "lease" else "failed"
    )
    assert not worker.store.artifacts(run.id)
    text = result.model_dump_json() + json.dumps(
        [e.model_dump() for e in worker.store.events(run.id)]
    )
    assert secret not in text + caplog.text
    for database in tmp_path.glob("*.sqlite3*"):
        assert secret.encode() not in database.read_bytes()
    with pytest.raises(Stopped), worker.store.transaction() as db:
        worker.store.guard(db, run.id, worker.owner)


def test_business_write_failure_rolls_back(tmp_path: Path, monkeypatch: Any) -> None:
    worker = Worker(Settings(tmp_path))
    run = worker.store.create(ISSUE)
    original = worker.store._event

    def fail(
        db: sqlite3.Connection, run_id: str, kind: str, node: str | None = None, **data: Any
    ) -> None:
        original(db, run_id, kind, node, **data)
        if kind == "node_completed":
            raise sqlite3.OperationalError("FAKE_KEY_should_not_persist")

    monkeypatch.setattr(worker.store, "_event", fail)
    worker.tick()
    assert worker.store.get(run.id).status == "needs_attention"
    assert worker.store.get(run.id).error == "storage_error"
    assert worker.store.artifacts(run.id) == []
    assert not any(e.kind == "node_completed" for e in worker.store.events(run.id))
    monkeypatch.setattr(worker.store, "_event", original)
    worker.store.resume(run.id)
    worker.tick()
    assert worker.store.get(run.id).status == "awaiting_approval"
    assert len(worker.store.artifacts(run.id)) == 4


def test_checkpoint_write_failure_is_resumable(tmp_path: Path, monkeypatch: Any) -> None:
    worker = Worker(Settings(tmp_path))
    run = worker.store.create(ISSUE)
    original = SqliteSaver.put

    def fail(self: Any, *args: Any, **kwargs: Any) -> Any:
        checkpoint = args[1]
        if checkpoint["channel_values"].get("last_node") == "planner":
            raise sqlite3.OperationalError("FAKE_KEY_checkpoint_secret")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(SqliteSaver, "put", fail)
    worker.tick()
    assert worker.store.get(run.id).status == "needs_attention"
    assert worker.store.get(run.id).error == "storage_error"
    assert [a.node for a in worker.store.artifacts(run.id)] == ["planner"]
    monkeypatch.setattr(SqliteSaver, "put", original)
    worker.store.resume(run.id)
    worker.tick()
    assert worker.store.get(run.id).status == "awaiting_approval"
    assert len([e for e in worker.store.events(run.id) if e.kind == "node_completed"]) == 4


def test_cancel_after_committed_node(tmp_path: Path) -> None:
    worker = Worker(Settings(tmp_path))
    run = worker.store.create(ISSUE)
    owner = "owner"
    assert worker.store.claim(owner, 30, 900) == run.id
    worker.store.complete_node(run.id, owner, "planner", FakeProvider().execute("planner", ISSUE))
    worker.store.cancel(run.id)
    with pytest.raises(Stopped):
        worker.store.boundary(run.id, owner, "coder")
    worker.store.finish(run.id, owner)
    assert worker.store.get(run.id).status == "cancelled"
    assert [a.node for a in worker.store.artifacts(run.id)] == ["planner"]


def test_real_commit_failure(tmp_path: Path, monkeypatch: Any) -> None:
    worker = Worker(Settings(tmp_path))
    run = worker.store.create(ISSUE)
    connect = sqlite3.connect

    class Connection(sqlite3.Connection):
        fail_commit = False

        def execute(self, sql: str, *args: Any, **kwargs: Any) -> sqlite3.Cursor:
            if "INSERT OR IGNORE INTO artifacts" in sql:
                self.fail_commit = True
            return super().execute(sql, *args, **kwargs)

        def commit(self) -> None:
            if self.fail_commit:
                raise sqlite3.OperationalError("injected commit failure")
            super().commit()

    def fault_connect(*args: Any, **kwargs: Any) -> sqlite3.Connection:
        kwargs["factory"] = Connection
        return cast(sqlite3.Connection, connect(*args, **kwargs))

    monkeypatch.setattr(sqlite3, "connect", fault_connect)
    worker.tick()
    assert worker.store.get(run.id).status == "needs_attention"
    assert worker.store.get(run.id).error == "storage_error"
    assert worker.store.artifacts(run.id) == []
    assert not any(e.kind == "node_completed" for e in worker.store.events(run.id))
    monkeypatch.setattr(sqlite3, "connect", connect)
    worker.store.resume(run.id)
    worker.tick()
    assert worker.store.get(run.id).status == "awaiting_approval"


def test_simultaneous_cancel_and_completion(tmp_path: Path) -> None:
    worker = Worker(Settings(tmp_path))
    run = worker.store.create(ISSUE)
    owner = "racing-owner"
    assert worker.store.claim(owner, 30, 900) == run.id
    barrier = Barrier(2)

    def complete() -> None:
        barrier.wait(timeout=5)
        try:
            worker.store.complete_node(run.id, owner, "planner", {})
        except Stopped as exc:
            assert exc.code == "cancelled"

    def cancel() -> None:
        barrier.wait(timeout=5)
        worker.store.cancel(run.id)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(complete), pool.submit(cancel)]
        for future in futures:
            future.result(timeout=10)
    with pytest.raises(Stopped):
        worker.store.boundary(run.id, owner, "coder")
    worker.store.finish(run.id, owner)
    assert worker.store.get(run.id).status == "cancelled"
    artifacts = worker.store.artifacts(run.id)
    assert len(artifacts) in (0, 1)
    assert len([e for e in worker.store.events(run.id) if e.kind == "node_completed"]) == len(
        artifacts
    )
