from pathlib import Path
from typing import Any

import httpx
import pytest

from agentforge.publisher import GitHub, PublishError, publish
from agentforge.store import Conflict, Store
from agentforge.tools import BASE, Workspace


def ready(root: Path) -> tuple[Store, str, str]:
    store = Store(root / "business.sqlite3")
    rid = store.create("https://github.com/zzzy7c/test/issues/2").id
    store.claim("test", 30, 900)
    ws = Workspace(root / "fixture", rid, lambda *a, **k: None)
    ws.create(store.get(rid).issue_url)
    ws.patch("app.py", "value + value", "value * value")
    patch = ws.diff()
    ws.clean()
    for node, result in [
        ("planner", {}),
        ("coder", patch),
        ("tester", {k: {"exit_code": 0} for k in ("regression", "lint", "acceptance")}),
        ("reviewer", {"approved": True}),
    ]:
        store.complete_node(
            rid, "test", node, {"simulated": False, "base_sha": BASE, "result": result}
        )
    store.finish(rid, "test")
    digest = store.review(rid)["digest"]
    store.decide(rid, digest, True)
    return store, rid, digest


class Remote:
    def __init__(self, lost: str = ""):
        self.ref: Any = None
        self.prs: list[Any] = []
        self.lost = lost
        self.writes: list[str] = []
        self.base = BASE

    def request(self, method: str, path: str, **kwargs: Any) -> Any:
        if method == "POST":
            self.writes.append(path)
        if path == "git/ref/heads/main":
            return {"object": {"sha": self.base}}
        if path.startswith("git/commits/"):
            return {"tree": {"sha": "tree"}}
        if path == "git/trees":
            assert kwargs["json"]["tree"][0]["path"] == "app.py"
            return {"sha": "new-tree"}
        if path == "git/commits":
            assert kwargs["json"]["parents"] == [BASE]
            return {"sha": "commit"}
        if path.startswith("git/ref/heads/"):
            return self.ref
        if path == "git/refs":
            assert kwargs["json"]["ref"].startswith("refs/heads/agentforge/")
            self.ref = {"object": {"sha": "commit"}}
            result = self.ref
        elif path == "pulls" and method == "GET":
            return self.prs
        elif path == "pulls":
            assert kwargs["json"]["draft"] is True
            result = {
                "draft": True,
                "state": "open",
                "head": {"sha": "commit"},
                "base": {"ref": "main"},
                "html_url": "https://github.com/zzzy7c/test/pull/999",
            }
            self.prs.append(result)
        else:
            raise AssertionError(path)
        if path == self.lost:
            self.lost = ""
            raise PublishError("publication_uncertain")
        return result


@pytest.mark.parametrize("lost", ["", "git/refs", "pulls"])
def test_reconcile_lost_response(tmp_path: Path, lost: str) -> None:
    store, rid, digest = ready(tmp_path)
    remote = Remote(lost)
    if lost:
        with pytest.raises(Conflict, match="publication_uncertain"):
            publish(store, tmp_path, rid, digest, remote)
        assert store.get(rid).status == "needs_attention"
    result = publish(store, tmp_path, rid, digest, remote)
    assert store.get(rid).status == "completed"
    assert result["commit_sha"] == "commit"
    publish(store, tmp_path, rid, digest, remote)
    assert remote.writes.count("git/refs") == remote.writes.count("pulls") == 1


def test_base_move_and_stale_approval(tmp_path: Path) -> None:
    store, rid, digest = ready(tmp_path)
    remote = Remote()
    remote.base = "moved"
    with pytest.raises(Conflict, match="publication_base_moved"):
        publish(store, tmp_path, rid, digest, remote)
    assert not remote.writes
    with store.transaction() as db:
        db.execute("UPDATE artifacts SET content='{}' WHERE run_id=? AND node='coder'", (rid,))
    with pytest.raises(Conflict, match="approval"):
        publish(store, tmp_path, rid, digest, remote)
    assert not remote.writes


@pytest.mark.parametrize("status", [401, 403, 429, 500])
def test_http_failure_redacted(status: int) -> None:
    api = GitHub("secret-token")
    api.client.close()
    api.client = httpx.Client(
        base_url="https://example.invalid/",
        transport=httpx.MockTransport(lambda r: httpx.Response(status, text="secret-token")),
    )
    try:
        with pytest.raises(PublishError) as exc:
            api.request("POST", "pulls", json={})
        assert "secret-token" not in str(exc.value)
    finally:
        api.client.close()


def test_publish_endpoint_requires_current_real_approval(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    from agentforge.api import create_app
    from agentforge.config import Settings

    store, rid, digest = ready(tmp_path)
    client = TestClient(create_app(Settings(tmp_path)))
    body = {"digest": digest, "approved": True}
    assert (
        client.post(
            f"/runs/{rid}/publish", json=body, headers={"Origin": "https://evil.example"}
        ).status_code
        == 403
    )
    assert client.post(f"/runs/{rid}/publish", json={**body, "approved": False}).status_code == 409
    with store.transaction() as db:
        db.execute("DELETE FROM approvals WHERE run_id=?", (rid,))
    assert client.post(f"/runs/{rid}/publish", json=body).status_code == 409


def test_branch_conflict_is_not_overwritten(tmp_path: Path) -> None:
    store, rid, digest = ready(tmp_path)
    remote = Remote()
    remote.ref = {"object": {"sha": "someone-else"}}
    with pytest.raises(Conflict, match="publication_branch_conflict"):
        publish(store, tmp_path, rid, digest, remote)
    assert "git/refs" not in remote.writes
    assert "pulls" not in remote.writes
    assert store.get(rid).status == "needs_attention"


def test_frozen_acceptance_runs_all_parameterized_cases(tmp_path: Path) -> None:
    import subprocess
    import sys

    from agentforge.agent import acceptance_command

    source = """import pytest
@pytest.mark.parametrize("value", [-3, 0, 5])
def test_square(value):
    assert value * value >= 0
"""
    args = acceptance_command(source)
    args[0] = sys.executable
    result = subprocess.run(args, check=False, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "3 passed" in result.stdout
    args = acceptance_command(source.replace("value * value >= 0", "value == 0"))
    args[0] = sys.executable
    result = subprocess.run(args, check=False, capture_output=True, text=True, timeout=30)
    assert result.returncode == 1
    assert "2 failed, 1 passed" in result.stdout


@pytest.mark.parametrize("journal", ["active-model.json", "tools/active-container.json"])
def test_publication_cleanup_gate(tmp_path: Path, journal: str) -> None:
    store, rid, digest = ready(tmp_path)
    path = tmp_path / journal
    path.parent.mkdir(exist_ok=True)
    path.write_text('{"name":"invalid-unconfirmed-container"}')
    remote = Remote()
    with pytest.raises(Conflict, match="cleanup_unconfirmed"):
        publish(store, tmp_path, rid, digest, remote)
    assert path.exists()
    assert not remote.writes
    assert store.get(rid).status == "awaiting_approval"


def test_publication_requires_confirmed_container_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from agentforge.tools import ContainerRunner, ToolError

    store, rid, digest = ready(tmp_path)
    remote = Remote()
    attempts = []

    def recover(self: ContainerRunner) -> None:
        attempts.append(True)
        raise ToolError("cleanup_unconfirmed")

    monkeypatch.setattr(ContainerRunner, "recover", recover)
    with pytest.raises(Conflict, match="cleanup_unconfirmed"):
        publish(store, tmp_path, rid, digest, remote)
    assert attempts and not remote.writes


@pytest.mark.parametrize("lost", ["git/refs", "pulls"])
def test_api_reconciles_publishing_after_process_interruption(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, lost: str
) -> None:
    from fastapi.testclient import TestClient

    import agentforge.publisher as module
    from agentforge.api import create_app
    from agentforge.config import Settings

    class InterruptedRemote(Remote):
        def request(self, method: str, path: str, **kwargs: Any) -> Any:
            result = super().request(method, path, **kwargs)
            if method == "POST" and path == lost:
                raise SystemExit("simulate publisher process loss after remote success")
            return result

    store, rid, digest = ready(tmp_path)
    remote = InterruptedRemote()
    with pytest.raises(SystemExit):
        publish(store, tmp_path, rid, digest, remote)
    assert store.get(rid).status == "publishing"
    monkeypatch.setattr(module, "GitHub", lambda token: remote)
    # Supply close for the product-owned client, without using any network.
    remote.client = type("Client", (), {"close": lambda self: None})()  # type: ignore[attr-defined]
    response = TestClient(create_app(Settings(tmp_path))).post(
        f"/runs/{rid}/publish", json={"digest": digest, "approved": True}
    )
    assert response.status_code == 200
    assert store.get(rid).status == "completed"
    assert remote.writes.count("git/refs") == remote.writes.count("pulls") == 1


@pytest.mark.parametrize(
    "missing",
    [
        "AGENTFORGE_PROVIDER",
        "AGENTFORGE_MODEL_URL",
        "AGENTFORGE_MODEL_MODEL",
        "AGENTFORGE_MODEL_KEY",
        "AGENTFORGE_TOOL_IMAGE",
    ],
)
def test_real_preparation_rejects_configuration_before_writing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, missing: str
) -> None:
    import scripts.prepare_stage5_live as script

    for key, value in {
        "AGENTFORGE_PROVIDER": "chat_completions",
        "AGENTFORGE_MODEL_URL": "https://example.invalid/v1",
        "AGENTFORGE_MODEL_MODEL": "test",
        "AGENTFORGE_MODEL_KEY": "fake",
        "AGENTFORGE_TOOL_IMAGE": "sha256:" + "a" * 64,
    }.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv(missing)
    monkeypatch.setattr(script, "ROOT", tmp_path)
    old = tmp_path / "docs/stage5/evidence/live-preapproval.json"
    old.parent.mkdir(parents=True)
    old.write_text("preserve existing evidence")
    assert script.main() == 2
    assert old.read_text() == "preserve existing evidence"
    assert not (tmp_path / ".agentforge").exists()


def test_real_preparation_rejects_simulated_final_artifacts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import scripts.prepare_stage5_live as script
    from agentforge.config import Settings

    for key, value in {
        "AGENTFORGE_PROVIDER": "chat_completions",
        "AGENTFORGE_MODEL_URL": "https://example.invalid/v1",
        "AGENTFORGE_MODEL_MODEL": "test",
        "AGENTFORGE_MODEL_KEY": "fake",
        "AGENTFORGE_TOOL_IMAGE": "sha256:" + "a" * 64,
    }.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(script, "ROOT", tmp_path)

    class SimulatedWorker:
        def __init__(self, settings: Settings):
            settings.prepare()
            self.store = Store(settings.data_dir / "business.sqlite3")

        def tick(self) -> None:
            rid = self.store.claim("fake", 30, 900)
            assert rid
            for node in ("planner", "coder", "tester", "reviewer"):
                self.store.complete_node(rid, "fake", node, {"simulated": True})
            self.store.finish(rid, "fake")

    monkeypatch.setattr(script, "Worker", SimulatedWorker)
    assert script.main() == 1
