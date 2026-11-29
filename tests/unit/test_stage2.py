import time
import uuid
from pathlib import Path

import pytest

from agentforge.tools import ContainerRunner, ToolError, Workspace


def test_restricted_paths_and_patch(tmp_path: Path) -> None:
    events = []
    ws = Workspace(tmp_path, str(uuid.uuid4()), lambda kind, **data: events.append(kind))
    ws.create("https://github.com/zzzy7c/test/issues/1")
    try:
        for path in ("../app.py", "/etc/passwd", "C:/secret", ".env", ".git/config"):
            with pytest.raises(ToolError, match="path_denied"):
                ws.read(path)
        with pytest.raises(ToolError, match="path_denied"):
            ws.patch("test_regression.py", "x", "y")
        assert "app.py" in ws.search("FastAPI")
        ws.patch("app.py", "value + value", "value * value")
        assert ws.diff() == ws.diff()
        assert events.count("tool_denied") == 6
    finally:
        ws.clean()
    assert not ws.path.exists()


def test_unknown_command_and_immutable_image(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        ContainerRunner(tmp_path, "latest")
    ws = Workspace(tmp_path, str(uuid.uuid4()), lambda *args, **kwargs: None)
    runner = ContainerRunner(tmp_path, "sha256:" + "0" * 64)
    with pytest.raises(ToolError, match="command_denied"):
        runner.run(ws, "pip install bad", lambda: None)


def test_unconfirmed_cleanup_keeps_journal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    runner = ContainerRunner(tmp_path, "sha256:" + "0" * 64)
    runner.journal.write_text('{"name":"agentforge-' + "0" * 32 + '"}')

    def unavailable(*args: object, **kwargs: object) -> str:
        raise ToolError("tool_error")

    monkeypatch.setattr("agentforge.tools.command", unavailable)
    start = time.monotonic()
    with pytest.raises(ToolError, match="cleanup_unconfirmed"):
        runner.recover()
    assert runner.journal.exists() and time.monotonic() - start < 1


def test_disabled_tools_still_block_on_pending_container(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from agentforge.config import Settings
    from agentforge.worker import Worker

    worker = Worker(Settings(tmp_path))
    run = worker.store.create("https://github.com/zzzy7c/test/issues/1")
    journal = tmp_path / "tools/active-container.json"
    journal.parent.mkdir()
    journal.write_text('{"name":"agentforge-' + "a" * 32 + '"}')

    def unavailable(*args: object, **kwargs: object) -> str:
        raise ToolError("tool_error")

    monkeypatch.setattr("agentforge.tools.command", unavailable)
    with pytest.raises(ToolError, match="cleanup_unconfirmed"):
        worker.tick()
    assert worker.store.get(run.id).status == "queued"
    assert journal.exists()
    monkeypatch.setattr("agentforge.tools.command", lambda *args, **kwargs: "")
    assert worker.tick()
    assert not journal.exists()
    assert worker.store.get(run.id).status == "awaiting_approval"


@pytest.mark.parametrize("stop_code", ["cancelled", "task_timeout", "lease_lost"])
def test_stop_during_create_never_starts_container(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stop_code: str
) -> None:
    from agentforge.store import Stopped

    calls: list[str] = []
    stopped = False

    def command(args: list[str], **kwargs: object) -> str:
        nonlocal stopped
        calls.append(args[1])
        if args[1] == "create":
            stopped = True
        return ""

    def guard() -> None:
        if stopped:
            raise Stopped(stop_code)

    monkeypatch.setattr("agentforge.tools.command", command)
    runner = ContainerRunner(tmp_path, "sha256:" + "0" * 64)
    ws = Workspace(tmp_path, str(uuid.uuid4()), lambda *args, **kwargs: None)
    with pytest.raises(Stopped, match=stop_code):
        runner._execute(ws, ["python", "-c", "pass"], guard, 120)
    assert calls == ["create", "rm", "ps"]
    assert not runner.journal.exists()


def test_cleanup_commands_share_deadline(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    clock = [0.0]
    budgets: list[float] = []

    def command(args: list[str], *, timeout: float) -> str:
        budgets.append(timeout)
        clock[0] += 2.5
        return ""

    monkeypatch.setattr("agentforge.tools.time.monotonic", lambda: clock[0])
    monkeypatch.setattr("agentforge.tools.command", command)
    ContainerRunner(tmp_path).stop("agentforge-" + "0" * 32)
    assert budgets == [3, 3.5]


def test_tool_deadline_includes_create(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import subprocess

    clock = [0.0]
    calls: list[str] = []

    def command(args: list[str], *, timeout: float) -> str:
        calls.append(args[1])
        if args[1] == "create":
            assert timeout == 0.5
            clock[0] += timeout
            raise subprocess.TimeoutExpired(args, timeout)
        return ""

    monkeypatch.setattr("agentforge.tools.time.monotonic", lambda: clock[0])
    monkeypatch.setattr("agentforge.tools.command", command)
    runner = ContainerRunner(tmp_path, "sha256:" + "0" * 64)
    ws = Workspace(tmp_path, str(uuid.uuid4()), lambda *args, **kwargs: None)
    with pytest.raises(ToolError, match="tool_timeout"):
        runner._execute(ws, ["python", "-c", "pass"], lambda: None, 0.5)
    assert calls == ["create", "rm", "ps"]
