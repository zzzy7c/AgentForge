"""Actual Docker acceptance; explicit invocation, never part of offline pytest."""

import json
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient

from agentforge.api import create_app
from agentforge.config import Settings
from agentforge.store import Stopped, Store
from agentforge.tools import BASE, ROOT, ContainerRunner, ToolError, Workspace, command
from agentforge.worker import Worker


def main() -> None:
    if not __debug__:
        raise RuntimeError("Optimized mode unsupported")
    evidence = ROOT / "docs/stage2/evidence"
    image = command(
        ["docker", "image", "inspect", "agentforge-stage2:1", "--format", "{{.Id}}"]
    ).strip()
    original = (ROOT / "fixtures/demo/app.py").read_bytes()
    head = command(["git", "rev-parse", "HEAD"])
    events: list[dict[str, Any]] = []
    report: dict[str, Any] = {
        "image": image,
        "base_sha": BASE,
        "host": sys.platform,
        "events": events,
    }
    with tempfile.TemporaryDirectory(prefix="阶段二 space-") as temp:
        root = Path(temp)
        ws = Workspace(
            root, str(uuid.uuid4()), lambda kind, **data: events.append({"kind": kind, **data})
        )
        ws.create("https://github.com/zzzy7c/test/issues/1")
        runner = ContainerRunner(root, image)
        assert runner.run(ws, "regression", lambda: None)["exit_code"] == 0
        for path in (
            "../app.py",
            "/etc/passwd",
            "C:/Windows/win.ini",
            ".git",
            ".env",
            "test_regression.py",
        ):
            try:
                ws.patch(path, "x", "y")
            except ToolError:
                pass
            else:
                raise AssertionError(path)
        try:
            runner.run(ws, "sh -c echo bad", lambda: None)
        except ToolError:
            pass
        else:
            raise AssertionError("command allowed")
        ws.patch("app.py", "value + value", "value * value")
        assert ws.diff() == ws.diff()
        assert runner.run(ws, "regression", lambda: None)["exit_code"] == 0
        # Trusted probe proves security properties from inside the actual container.
        probe = 'import os,socket; from pathlib import Path; assert os.getuid()==65534; assert not Path("/var/run/docker.sock").exists(); assert not any("TOKEN" in k or k.endswith("API_KEY") or k.startswith("STAGE0_") for k in os.environ); assert len(socket.if_nameindex())==1; print("security-ok")'
        assert runner._execute(ws, ["python", "-c", probe], lambda: None, 120)["exit_code"] == 0
        hang = [
            "python",
            "-c",
            'import subprocess,time; subprocess.Popen(["python","-c","import time; time.sleep(999)"]); time.sleep(999)',
        ]
        start = time.monotonic()
        try:
            runner._execute(ws, hang, lambda: None, 120)
        except ToolError as exc:
            assert exc.code == "tool_timeout"
        else:
            raise AssertionError("timeout missing")
        report["timeout_elapsed"] = time.monotonic() - start
        assert report["timeout_elapsed"] < 130
        # API cancellation uses the same Store guard as Worker, with a live container.
        settings = Settings(root / "api")
        client = TestClient(create_app(settings))
        store = Store(settings.data_dir / "business.sqlite3")
        run = client.post(
            "/runs", json={"issue_url": "https://github.com/zzzy7c/test/issues/1"}
        ).json()
        run_id = run["id"]
        assert store.claim("probe", 30, 900) == run_id
        errors = []

        def guard() -> None:
            with store.transaction() as db:
                store.guard(db, run_id, "probe")

        def execute() -> None:
            try:
                runner._execute(ws, hang, guard, 120)
            except Stopped as exc:
                errors.append(exc.code)

        thread = threading.Thread(target=execute)
        thread.start()
        limit = time.monotonic() + 10
        while not runner.journal.exists():
            assert time.monotonic() < limit
            time.sleep(0.05)
        time.sleep(1)
        start = time.monotonic()
        assert client.post(f"/runs/{run_id}/cancel").status_code == 200
        thread.join(10)
        assert not thread.is_alive() and errors == ["cancelled"]
        report["cancel_elapsed"] = time.monotonic() - start
        assert not runner.journal.exists()
        ws.clean()
        # Actual Worker integration, retains evidence in events and cleans worktree.
        worker = Worker(Settings(root / "worker", tool_image=image))
        task = worker.store.create("https://github.com/zzzy7c/test/issues/1")
        worker.tick()
        assert worker.store.get(task.id).status == "awaiting_approval"
        report["worker_events"] = [e.model_dump() for e in worker.store.events(task.id)]
        assert not (root / "worker/tools/worktrees" / task.id).exists()
    assert (ROOT / "fixtures/demo/app.py").read_bytes() == original
    assert command(["git", "rev-parse", "HEAD"]) == head
    report["original_checkout_unchanged"] = True
    report["result"] = "passed"
    (evidence / "containers.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print("Docker acceptance passed")


if __name__ == "__main__":
    main()
