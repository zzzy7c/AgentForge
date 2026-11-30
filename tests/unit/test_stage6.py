"""Evaluation arithmetic and immutable input checks, independent of paid models."""

from pathlib import Path
from typing import Any

import pytest

from agentforge.evaluation import load_tasks, summarize


def test_frozen_dataset() -> None:
    assert len(load_tasks()) == 10


def test_metrics_include_errors_and_unknown_usage() -> None:
    rows: list[dict[str, Any]] = [
        {
            "strategy": "multi",
            "success": True,
            "reason": None,
            "attempts": 2,
            "seconds": 10,
            "usage": [{"usage": {"total_tokens": 40}}, {"usage": None}],
        },
        {
            "strategy": "multi",
            "success": False,
            "reason": "model_timeout",
            "attempts": 0,
            "seconds": 30,
            "usage": [{"usage": {"prompt_tokens": 8}}],
        },
    ]
    result = summarize(rows)
    assert result["multi"]["total"] == 2
    assert result["multi"]["successes"] == 1
    assert result["multi"]["median_seconds"] == 20
    assert result["multi"]["p95_seconds"] == 30
    assert result["multi"]["missing_usage_ratio"] == 2 / 3
    assert result["multi"]["estimated_cost"] is None
    assert result["multi"]["failure_reasons"] == {"model_timeout": 1}
    assert result["single"]["median_seconds"] is None


def test_changed_input_rejected(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import shutil

    from agentforge import evaluation
    from agentforge.tools import ROOT

    shutil.copytree(
        ROOT / "docs/stage6", tmp_path / "docs/stage6", ignore=shutil.ignore_patterns("evidence")
    )
    monkeypatch.setattr(evaluation, "ROOT", tmp_path)
    task = evaluation.load_tasks()[0]
    (tmp_path / task["issue_input"]).write_text("changed")
    with pytest.raises(ValueError, match="Frozen input"):
        evaluation.load_tasks()


def test_evaluation_clean_batches_release_fence(tmp_path: Path) -> None:
    from agentforge.evaluation import evaluation_session

    with evaluation_session(tmp_path) as first:
        assert (tmp_path / "stage6-control/active-batch.json").exists()
    assert not (tmp_path / "stage6-control/active-batch.json").exists()
    with evaluation_session(tmp_path) as second:
        assert first != second
    assert (tmp_path / "stage6-control/evaluation.lock").exists()


@pytest.mark.parametrize("kind", ["model", "container"])
def test_evaluation_uncertain_stop_blocks_next_batch(tmp_path: Path, kind: str) -> None:
    from agentforge.evaluation import evaluation_session
    from agentforge.model import ModelError

    journal = "active-model.json" if kind == "model" else "tools/active-container.json"
    with (
        pytest.raises(ModelError, match="cleanup_unconfirmed"),
        evaluation_session(tmp_path) as batch,
    ):
        path = batch / "task" / journal
        path.parent.mkdir(parents=True)
        path.write_text("{}")
    assert path.exists()
    with pytest.raises(ModelError, match="cleanup_unconfirmed"), evaluation_session(tmp_path):
        pytest.fail("New batch must not start")


@pytest.mark.parametrize("journal", ["active-model.json", "tools/active-container.json"])
def test_evaluation_legacy_journal_blocks_start(tmp_path: Path, journal: str) -> None:
    from agentforge.evaluation import evaluation_session
    from agentforge.model import ModelError

    path = tmp_path / "stage6-old" / "task" / journal
    path.parent.mkdir(parents=True)
    path.write_text("invalid journal")
    with pytest.raises(ModelError, match="cleanup_unconfirmed"), evaluation_session(tmp_path):
        pytest.fail("Legacy batch must be checked")
    assert path.read_text() == "invalid journal"


def test_evaluation_concurrent_process_and_killed_restart(tmp_path: Path) -> None:
    import subprocess
    import sys

    from agentforge.evaluation import evaluation_session
    from agentforge.model import ModelError
    from agentforge.tools import ROOT

    child = subprocess.Popen(
        [
            sys.executable,
            "-u",
            "-c",
            (
                "import sys;from pathlib import Path;"
                "from agentforge.evaluation import evaluation_session;"
                "session=evaluation_session(Path(sys.argv[1]));session.__enter__();"
                "print('locked',flush=True);sys.stdin.read()"
            ),
            str(tmp_path),
        ],
        cwd=ROOT,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        assert child.stdout is not None
        assert child.stdout.readline().strip() == "locked"
        with pytest.raises(ModelError, match="evaluation_busy"), evaluation_session(tmp_path):
            pytest.fail("Concurrent process must not start")
        child.kill()
        child.wait(timeout=10)
        # Windows may report a busy lock briefly after the killed process exits.
        import time

        deadline = time.monotonic() + 5
        while True:
            with pytest.raises(ModelError) as stopped, evaluation_session(tmp_path):
                pytest.fail("Restart must not bypass killed batch")
            if stopped.value.code == "cleanup_unconfirmed":
                break
            assert stopped.value.code == "evaluation_busy"
            assert time.monotonic() < deadline
            time.sleep(0.05)
        assert (tmp_path / "stage6-control/active-batch.json").exists()
    finally:
        if child.poll() is None:
            child.kill()
        child.communicate(timeout=10)


def test_live_entry_refuses_fenced_batch_before_worker(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    from scripts import evaluate_stage6

    monkeypatch.setattr(evaluate_stage6, "ROOT", tmp_path)
    monkeypatch.setenv("AGENTFORGE_PROVIDER", "chat_completions")
    for name in ("URL", "MODEL", "KEY"):
        monkeypatch.setenv("AGENTFORGE_MODEL_" + name, "offline-test")
    monkeypatch.setenv("AGENTFORGE_TOOL_IMAGE", "sha256:" + "a" * 64)
    control = tmp_path / ".agentforge/stage6-control"
    control.mkdir(parents=True)
    (control / "active-batch.json").write_text("partial")

    def denied(*args: Any) -> int:
        pytest.fail("Must refuse before creating Worker or making requests")

    monkeypatch.setattr(evaluate_stage6, "live_batch", denied)
    assert evaluate_stage6.live(tmp_path / "new-evidence") == 1
    assert not (tmp_path / "new-evidence").exists()
