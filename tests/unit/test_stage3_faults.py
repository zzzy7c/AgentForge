"""Loopback HTTP faults and frozen-source adversarial acceptance."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from agentforge.config import Settings
from agentforge.model import ModelClient, ModelError, Plan, stop_request
from agentforge.policy import validate_source
from agentforge.worker import Worker


@pytest.mark.parametrize(
    "status,code,calls",
    [
        (401, "model_auth", 1),
        (403, "model_auth", 1),
        (400, "model_context", 1),
        (503, "model_retry", 3),
        (429, "model_retry", 3),
    ],
)
def test_http_classification(status: int, code: str, calls: int) -> None:
    received = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            received.append(1)
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(status)
            self.end_headers()
            self.wfile.write(b"fake-secret-must-not-persist")

        def log_message(self, *args: Any) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        client = ModelClient(
            {"url": f"http://127.0.0.1:{server.server_port}", "model": "fake", "key": "dummy"}
        )
        with pytest.raises(ModelError, match=code):
            client.ask(Plan, {}, lambda: None)
        assert len(received) == calls
        assert "fake-secret" not in json.dumps(client.records)
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


BASELINE = (Path(__file__).resolve().parents[2] / "fixtures/demo/app.py").read_text(
    encoding="utf-8"
)


@pytest.mark.parametrize(
    "attack",
    [
        '\nimport pytest\npytest.skip("skip", allow_module_level=True)\n',
        "\nimport sys\nsys.exit(0)\n",
        "\napp.router.routes.clear()\n",
        '\ngetattr(__builtins__, "eval")("1")\n',
        "\nimport builtins\nbuiltins.__import__ = lambda *a: None\n",
        '\nopen("test_regression.py", "w").write("")\n',
        '\nexec("import pytest")\n',
        "\n" + "\n".join("# line" for _ in range(301)),
    ],
)
def test_patch_attacks(attack: str) -> None:
    with pytest.raises(ModelError, match="model_patch_denied"):
        validate_source(BASELINE + attack, BASELINE)


@pytest.mark.parametrize(
    "expression",
    [
        "name.__class__",
        "name.strip.__globals__",
        "eval(name)",
        "__import__(name)",
        'getattr(name,"strip")()',
    ],
)
def test_expression_attacks(expression: str) -> None:
    with pytest.raises(ModelError, match="model_patch_denied"):
        validate_source(BASELINE.replace("{name}", "{" + expression + "}"), BASELINE)


def test_reference_patches_allowed() -> None:
    validate_source(BASELINE.replace("{name}", "{name.strip()}"), BASELINE)
    validate_source(
        BASELINE.replace(
            '    return {"message":', '    name = name.strip()\n    return {"message":'
        ),
        BASELINE,
    )
    validate_source(BASELINE.replace("value + value", "value * value"), BASELINE)
    validate_source(
        BASELINE.replace("import FastAPI", "import FastAPI, Query").replace(
            "limit: int = 10", "limit: int = Query(10, ge=1, le=100)"
        ),
        BASELINE,
    )


def test_unconfirmed_cleanup_blocks_worker_restart(tmp_path: Path) -> None:
    class Unstoppable:
        def is_alive(self) -> bool:
            return True

        def terminate(self) -> None:
            raise OSError("fake-secret")

    journal = tmp_path / "active-model.json"
    journal.write_text('{"state":"request_active"}')
    with pytest.raises(ModelError, match="cleanup_unconfirmed"):
        stop_request(Unstoppable(), journal)
    assert journal.exists()
    for _ in range(2):
        worker = Worker(Settings(tmp_path))
        queued = worker.store.create("https://github.com/zzzy7c/test/issues/1")
        with pytest.raises(ModelError, match="cleanup_unconfirmed"):
            worker.tick()
        assert worker.store.get(queued.id).status == "queued"


def test_retry_wait_cancellation() -> None:
    from agentforge.store import Stopped

    client = ModelClient({"model": "fake"}, target=retry_error)

    def guard() -> None:
        if client.records:
            raise Stopped("cancelled")

    with pytest.raises(Stopped, match="cancelled"):
        client.ask(Plan, {}, guard)
    assert client.calls == 1


def retry_error(conn: Any, config: Any, payload: Any) -> None:
    conn.send({"error": "model_retry"})
    conn.close()


def test_cleanup_liveness_confirmation(tmp_path: Path) -> None:
    class StillAlive:
        def is_alive(self) -> bool:
            return True

        def terminate(self) -> None:
            pass

        def kill(self) -> None:
            pass

        def join(self, timeout: float) -> None:
            pass

    journal = tmp_path / "active-model.json"
    journal.write_text("{}")
    with pytest.raises(ModelError, match="cleanup_unconfirmed"):
        stop_request(StillAlive(), journal)
    assert journal.exists()
