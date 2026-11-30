"""Stage3 bounded request and deterministic repair acceptance."""

import json
import multiprocessing as mp
import time
import uuid
from pathlib import Path
from typing import Any

import pytest

from agentforge.agent import execute
from agentforge.model import ModelClient, ModelError, Patch, Plan
from agentforge.store import Stopped, Store
from agentforge.tools import Workspace


def hanging(conn: Any, config: Any, payload: Any) -> None:
    time.sleep(60)


def invalid(conn: Any, config: Any, payload: Any) -> None:
    conn.send({"content": "not JSON"})
    conn.close()


def unavailable(conn: Any, config: Any, payload: Any) -> None:
    conn.send({"error": "model_retry"})
    conn.close()


@pytest.mark.parametrize(
    "target,code,calls",
    [(invalid, "model_invalid", 1), (unavailable, "model_retry", 3), (hanging, "model_timeout", 1)],
)
def test_request_faults(target: Any, code: str, calls: int) -> None:
    client = ModelClient({"model": "fake"}, target=target, seconds=1 if target is hanging else 5)
    with pytest.raises(ModelError, match=code):
        client.ask(Plan, {}, lambda: None)
    assert client.calls == calls
    assert not mp.active_children()


def test_cancel_request_and_next_request() -> None:
    client = ModelClient({"model": "fake"}, target=hanging)
    start = time.monotonic()

    def guard() -> None:
        if time.monotonic() - start > 1:
            raise Stopped("cancelled")

    with pytest.raises(Stopped, match="cancelled"):
        client.ask(Plan, {}, guard)
    assert time.monotonic() - start < 10
    assert not mp.active_children()
    client.target = invalid
    with pytest.raises(ModelError, match="model_invalid"):
        client.ask(Plan, {}, lambda: None)


def test_budgets() -> None:
    client = ModelClient({"model": "fake"}, limit=0)
    with pytest.raises(ModelError, match="model_budget"):
        client.ask(Plan, {}, lambda: None)
    with pytest.raises(ModelError, match="model_context"):
        client.ask(Plan, {"text": "x" * 48000}, lambda: None)


class FakeModel(ModelClient):
    def __init__(self, approved: bool = True, denied: bool = False):
        super().__init__({"model": "deterministic"})
        self.approved, self.denied = approved, denied

    def ask(self, schema: Any, context: Any, guard: Any) -> dict[str, Any]:
        guard()
        if schema is Plan:
            return {"steps": ["trim"], "acceptance": ["trim name"]}
        if schema is Patch:
            source = context["app.py"]
            return {
                "path": "test_regression.py" if self.denied else "app.py",
                "before": source,
                "after": source.replace("{name}", "{name.strip()}")
                if "{name}" in source
                else source + "\n",
            }
        return {"approved": self.approved, "reason": "checked"}


class FakeRunner:
    def __init__(self, failures: int):
        self.failures, self.verifications = failures, 0

    def run(self, workspace: Any, name: str, guard: Any) -> dict[str, Any]:
        guard()
        return {"exit_code": 0, "log": name}

    def _execute(self, *args: Any) -> dict[str, Any]:
        self.verifications += 1
        return {
            "exit_code": int(self.verifications <= self.failures),
            "log": "independent assertion",
        }


@pytest.mark.parametrize("failures,approved,expected", [(1, True, 2), (4, True, 3), (0, False, 3)])
def test_repairs(tmp_path: Path, failures: int, approved: bool, expected: int) -> None:
    store = Store(tmp_path / "db")
    run = store.create("https://github.com/zzzy7c/test/issues/1")
    owner = str(uuid.uuid4())
    store.claim(owner, 30, 120)
    workspace = Workspace(tmp_path / "tools", run.id, lambda *a, **kw: None)
    workspace.create(run.issue_url)

    class RuntimeFixture:
        runner = FakeRunner(failures)

    runtime: Any = RuntimeFixture()
    try:
        if failures > 2 or not approved:
            with pytest.raises(ModelError, match="repair_exhausted"):
                execute(store, run.id, owner, runtime, workspace, FakeModel(approved))
            assert not store.artifacts(run.id)
        else:
            execute(store, run.id, owner, runtime, workspace, FakeModel())
            store.finish(run.id, owner)
            assert store.get(run.id).status == "awaiting_approval"
        assert runtime.runner.verifications == expected
        attempts = [e for e in store.events(run.id) if e.kind == "agent_attempt"]
        assert len(attempts) == expected
        assert "app.py" in json.dumps(attempts[-1].data)
    finally:
        workspace.clean()


@pytest.mark.parametrize("reason", ["task_timeout", "lease_lost"])
def test_request_stop_reasons(reason: str) -> None:
    client = ModelClient({"model": "fake"}, target=hanging)
    start = time.monotonic()

    def guard() -> None:
        if time.monotonic() - start > 0.8:
            raise Stopped(reason)

    with pytest.raises(Stopped, match=reason):
        client.ask(Plan, {}, guard)
    assert time.monotonic() - start < 10
    assert not mp.active_children()


def test_model_cannot_write_tests(tmp_path: Path) -> None:
    store = Store(tmp_path / "db")
    run = store.create("https://github.com/zzzy7c/test/issues/1")
    store.claim("owner", 30, 120)
    workspace = Workspace(tmp_path / "tools", run.id, lambda *a, **kw: None)
    workspace.create(run.issue_url)
    original = workspace.read("test_regression.py")
    try:
        with pytest.raises(ModelError, match="model_tool_denied"):
            execute(store, run.id, "owner", None, workspace, FakeModel(denied=True))  # type: ignore[arg-type]
        assert workspace.read("test_regression.py") == original
    finally:
        workspace.clean()


@pytest.mark.parametrize("failures,expected", [(0, 1), (1, 2), (4, 3)])
def test_single_strategy_uses_same_tester(tmp_path: Path, failures: int, expected: int) -> None:
    store = Store(tmp_path / "db")
    run = store.create("https://github.com/zzzy7c/test/issues/1")
    owner = str(uuid.uuid4())
    store.claim(owner, 30, 120)
    workspace = Workspace(tmp_path / "tools", run.id, lambda *a, **kw: None)
    workspace.create(run.issue_url)

    class SingleModel(FakeModel):
        def ask(self, schema: Any, context: Any, guard: Any) -> dict[str, Any]:
            assert schema is Patch
            return super().ask(schema, context, guard)

    class RuntimeFixture:
        runner = FakeRunner(failures)

    runtime: Any = RuntimeFixture()
    try:
        if failures > 2:
            with pytest.raises(ModelError, match="repair_exhausted"):
                execute(
                    store,
                    run.id,
                    owner,
                    runtime,
                    workspace,
                    SingleModel(),
                    strategy="single",
                )
        else:
            execute(store, run.id, owner, runtime, workspace, SingleModel(), strategy="single")
            store.finish(run.id, owner)
            assert store.get(run.id).status == "awaiting_approval"
        assert RuntimeFixture.runner.verifications == expected
    finally:
        workspace.clean()
