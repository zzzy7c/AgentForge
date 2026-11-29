"""Real subprocess/HTTP acceptance checks; no production fault switches."""

import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import httpx
import pytest

from agentforge.config import Settings
from agentforge.worker import Worker

ROOT = Path(__file__).resolve().parents[2]
ISSUE = "https://github.com/zzzy7c/test/issues/1"


def wait(check: Any, seconds: float = 15) -> Any:
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        try:
            result = check()
            if result:
                return result
        except httpx.TransportError:
            pass
        time.sleep(0.05)
    raise AssertionError("condition timed out")


class Rig:
    def __init__(self, directory: Path):
        self.directory = directory
        self.processes: list[subprocess.Popen[bytes]] = []
        self.env = {
            key: value
            for key, value in os.environ.items()
            if not any(word in key.upper() for word in ("TOKEN", "KEY", "SECRET", "PASSWORD"))
        }
        self.env["AGENTFORGE_DATA_DIR"] = str(directory)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            self.port = sock.getsockname()[1]
        self.client = httpx.Client(
            base_url=f"http://127.0.0.1:{self.port}", timeout=2, trust_env=False
        )
        self.api = self.start_api()
        wait(lambda: self.client.get("/runs").status_code == 200)

    def start(self, *args: str) -> subprocess.Popen[bytes]:
        process = subprocess.Popen(
            [sys.executable, *args],
            cwd=ROOT,
            env=self.env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self.processes.append(process)
        return process

    def start_api(self) -> subprocess.Popen[bytes]:
        return self.start(
            "-m",
            "uvicorn",
            "agentforge.api:create_app",
            "--factory",
            "--host",
            "127.0.0.1",
            "--port",
            str(self.port),
        )

    def submit(self) -> str:
        response = self.client.post("/runs", json={"issue_url": ISSUE})
        assert response.status_code == 201
        return str(response.json()["id"])

    def get(self, run: str) -> dict[str, Any]:
        response = self.client.get(f"/runs/{run}")
        response.raise_for_status()
        return dict(response.json())

    def fault(self, mode: str, lease: float = 2) -> subprocess.Popen[bytes]:
        return self.start(
            "-m", "scripts.stage1_worker_fixture", mode, str(self.directory), "--lease", str(lease)
        )

    def stop(self, process: subprocess.Popen[bytes]) -> None:
        if process.poll() is None:
            process.kill()
        process.wait(timeout=10)

    def record(self, name: str, run: str, **extra: Any) -> None:
        target = os.environ.get("STAGE1_EVIDENCE_DIR")
        if target:
            data = {
                "case": name,
                "run": self.get(run),
                "pids": [p.pid for p in self.processes],
                "events": self.client.get(f"/runs/{run}/events").json(),
                "artifacts": self.client.get(f"/runs/{run}/artifacts").json(),
                **extra,
            }
            Path(target).mkdir(parents=True, exist_ok=True)
            (Path(target) / f"{name}.json").write_text(json.dumps(data, indent=2), encoding="utf-8")

    def close(self) -> None:
        for process in reversed(self.processes):
            self.stop(process)
        self.client.close()


@pytest.fixture
def rig(tmp_path: Path) -> Any:
    value = Rig(tmp_path)
    try:
        yield value
    finally:
        value.close()


@pytest.mark.parametrize(
    "mode", ["before_commit", "after_business", "after_checkpoint", "before_finish"]
)
def test_kill_at_deterministic_boundary(rig: Rig, mode: str) -> None:
    run = rig.submit()
    victim = rig.fault(mode)
    wait(lambda: (rig.directory / "ready").exists())
    rig.stop(victim)
    worker = Worker(Settings(rig.directory))
    wait(lambda: worker.tick() is False and worker.store.get(run).status == "needs_attention")
    before = rig.client.get(f"/runs/{run}/artifacts").json()
    assert len(before) == (0 if mode == "before_commit" else 4 if mode == "before_finish" else 1)
    assert rig.client.post(f"/runs/{run}/resume").status_code == 200
    resume = rig.fault("normal")
    assert resume.wait(timeout=15) == 0
    assert rig.get(run)["status"] == "awaiting_approval"
    events = rig.client.get(f"/runs/{run}/events").json()
    assert [e["node"] for e in events if e["kind"] == "node_completed"] == [
        "planner",
        "coder",
        "tester",
        "reviewer",
    ]
    assert len(rig.client.get(f"/runs/{run}/artifacts").json()) == 4
    calls = (rig.directory / "calls").read_text().splitlines()
    assert calls.count("planner") == (2 if mode == "before_commit" else 1)
    if mode != "before_commit":
        assert calls == ["planner", "coder", "tester", "reviewer"]
    rig.record(mode, run, provider_calls=calls, artifacts_before_resume=len(before))


def test_default_lease_and_live_competitor(rig: Rig) -> None:
    run, second = rig.submit(), rig.submit()
    victim = rig.fault("node", lease=30)
    wait(lambda: (rig.directory / "ready").exists())
    competitor = rig.start("-m", "agentforge.worker")
    # Hold for a full default lease to prove heartbeat renewal and live fencing.
    end = time.monotonic() + 31
    while time.monotonic() < end:
        assert rig.get(run)["status"] == "running"
        assert rig.get(second)["status"] == "queued"
        time.sleep(0.5)
    running_snapshot = rig.get(run)
    queued_snapshot = rig.get(second)
    deadline = running_snapshot["lease_until"]
    rig.stop(victim)
    assert rig.get(run)["status"] == "running"
    wait(lambda: rig.get(run)["status"] == "needs_attention", seconds=35)
    detected = time.time()
    assert detected >= deadline
    assert detected <= deadline + 2.5  # two 1s polls plus HTTP sampling tolerance
    wait(lambda: rig.get(second)["status"] == "awaiting_approval")
    assert rig.get(run)["error"] == "lease_lost"
    assert rig.client.post(f"/runs/{run}/resume").status_code == 200
    wait(lambda: rig.get(run)["status"] == "awaiting_approval")
    old_events = rig.client.get(f"/runs/{run}/events").json()
    rig.stop(rig.api)
    rig.api = rig.start_api()
    wait(lambda: rig.client.get("/runs").status_code == 200)
    assert rig.client.get(f"/runs/{run}/events").json() == old_events
    assert rig.client.post(f"/runs/{run}/resume").status_code == 409
    rig.record(
        "default_lease",
        run,
        lease_deadline=deadline,
        detected_at=detected,
        competitor_pid=competitor.pid,
        running_before_kill=running_snapshot,
        queued_during_live_owner=queued_snapshot,
        second_run=rig.get(second),
    )


def test_http_running_cancel(rig: Rig) -> None:
    run = rig.submit()
    victim = rig.fault("cancel")
    wait(lambda: (rig.directory / "ready").exists())
    assert rig.client.post(f"/runs/{run}/cancel").status_code == 200
    (rig.directory / "release").touch()
    assert victim.wait(timeout=10) == 0
    assert rig.get(run)["status"] == "cancelled"
    assert rig.get(run)["error"] == "cancelled"
    assert [a["node"] for a in rig.client.get(f"/runs/{run}/artifacts").json()] == ["planner"]
    assert (rig.directory / "calls").read_text().splitlines() == ["planner", "coder"]
    assert rig.client.post(f"/runs/{run}/resume").status_code == 409
    queued = rig.submit()
    assert rig.client.post(f"/runs/{queued}/cancel").json()["status"] == "cancelled"
    rig.record("http_cancel", run)


@pytest.mark.parametrize("stop_mode", ["cancel", "deadline"])
def test_stage3_http_cancel_queue(rig: Rig, stop_mode: str) -> None:
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    entered = threading.Event()
    calls: list[dict[str, Any]] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            calls.append(payload)
            if len(calls) == 1:
                entered.set()
                time.sleep(4)  # Deliberate late result after cancellation/deadline.
            schema = payload["response_format"]["json_schema"]["name"]
            if schema == "Plan":
                result: dict[str, Any] = {"steps": ["trim"], "acceptance": ["trim"]}
            elif schema == "Patch":
                result = {"path": "app.py", "before": "{name}", "after": "{name.strip()}"}
            else:
                result = {"approved": True, "reason": "checked"}
            body = json.dumps({"choices": [{"message": {"content": json.dumps(result)}}]}).encode()
            try:
                self.send_response(200)
                self.end_headers()
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

        def log_message(self, *args: Any) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        rig.env.update(
            {
                "AGENTFORGE_PROVIDER": "chat_completions",
                "AGENTFORGE_MODEL_URL": f"http://127.0.0.1:{server.server_port}",
                "AGENTFORGE_MODEL_MODEL": "offline-http",
                "AGENTFORGE_MODEL_KEY": "dummy",
            }
        )
        first, second = rig.submit(), rig.submit()
        process = rig.start(
            "-m",
            "scripts.stage3_worker_fixture",
            str(rig.directory),
            "30",
        )
        assert entered.wait(10)
        started = time.monotonic()
        if stop_mode == "deadline":
            from agentforge.store import Store

            with Store(rig.directory / "business.sqlite3").transaction() as db:
                db.execute("UPDATE runs SET deadline=? WHERE id=?", (time.time() + 0.3, first))
        if stop_mode == "cancel":
            assert rig.client.post(f"/runs/{first}/cancel").status_code == 200
        wait(lambda: rig.get(first)["status"] in ("cancelled", "failed"), seconds=10)
        stopped_seconds = time.monotonic() - started
        assert stopped_seconds < 10
        assert process.wait(timeout=15) == 0
        assert rig.get(first)["error"] == ("cancelled" if stop_mode == "cancel" else "task_timeout")
        assert rig.get(second)["status"] == "awaiting_approval"
        assert not (rig.directory / "active-model.json").exists()
        assert not rig.client.get(f"/runs/{first}/artifacts").json()
        time.sleep(4)  # Let the deliberately late HTTP reply finish.
        assert not rig.client.get(f"/runs/{first}/artifacts").json()
        assert len(calls) == 4  # Stopped task never progressed to Coder or retried.
        rig.record(
            "stage3-" + stop_mode,
            first,
            next_run=rig.get(second),
            calls=len(calls),
            stop_seconds=stopped_seconds,
        )
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
