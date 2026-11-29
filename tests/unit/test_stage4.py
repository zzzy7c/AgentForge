import os
from pathlib import Path

from fastapi.testclient import TestClient
from pytest import MonkeyPatch

from agentforge.api import create_app
from agentforge.config import Settings
from agentforge.store import Store


def test_live_fixture_identity_is_not_in_product_api(
    tmp_path: Path, monkeypatch: MonkeyPatch
) -> None:
    from scripts.stage4_live_api import create_live_app

    monkeypatch.setenv("AGENTFORGE_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("AGENTFORGE_LIVE_INSTANCE_ID", "one-off-live-instance")
    private = TestClient(create_live_app())
    assert private.get("/__fixture/identity").json() == {
        "instance": "one-off-live-instance",
        "pid": os.getpid(),
    }
    product = TestClient(create_app(Settings(tmp_path)))
    assert product.get("/__fixture/identity").status_code == 404


def ready(tmp_path: Path) -> tuple[Settings, TestClient, Store, str]:
    settings = Settings(tmp_path)
    client = TestClient(create_app(settings))
    store = Store(tmp_path / "business.sqlite3")
    run = store.create("https://github.com/zzzy7c/test/issues/1")
    assert store.claim("owner", 30, 900) == run.id
    for node in ["planner", "coder", "tester", "reviewer"]:
        store.complete_node(
            run.id, "owner", node, {"simulated": True, "text": "<script>alert(1)</script>"}
        )
    store.finish(run.id, "owner")
    return settings, client, store, run.id


def test_approval_binding_and_restart(tmp_path: Path) -> None:
    settings, client, store, rid = ready(tmp_path)
    review = client.get(f"/runs/{rid}/review").json()
    decision = {"digest": review["digest"], "approved": True}
    assert client.post(f"/runs/{rid}/decision", json=decision).status_code == 200
    assert (
        TestClient(create_app(settings)).get(f"/runs/{rid}/review").json()["approval"]["approved"]
        == 1
    )
    with store.transaction() as db:
        db.execute(
            "UPDATE artifacts SET content=? WHERE run_id=? AND node='coder'",
            ('{"diff":"changed"}', rid),
        )
    assert store.review(rid)["approval"] is None
    assert client.post(f"/runs/{rid}/decision", json=decision).status_code == 409
    assert store.get(rid).status == "awaiting_approval"


def test_rejection_and_local_origin(tmp_path: Path) -> None:
    _, client, store, rid = ready(tmp_path)
    decision = {"digest": store.review(rid)["digest"], "approved": False}
    for headers in [
        {"Origin": "https://evil.example"},
        {"Host": "evil.example"},
        {"Origin": "null"},
        {"Sec-Fetch-Site": "cross-site"},
    ]:
        assert (
            client.post(f"/runs/{rid}/decision", json=decision, headers=headers).status_code == 403
        )
    assert (
        client.post(
            f"/runs/{rid}/decision", json=decision, headers={"Origin": "http://testserver"}
        ).status_code
        == 200
    )
    assert store.get(rid).status == "cancelled"
    assert client.post(f"/runs/{rid}/decision", json=decision).status_code == 409


def test_uncertain_resume_denied(tmp_path: Path) -> None:
    _, client, store, rid = ready(tmp_path)
    with store.transaction() as db:
        db.execute(
            "UPDATE runs SET status='needs_attention',error='cleanup_unconfirmed' WHERE id=?",
            (rid,),
        )
    assert client.post(f"/runs/{rid}/resume").status_code == 409
