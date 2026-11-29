"""Supplemental real-container fault acceptance (explicit Docker prerequisite)."""

import json
import sys
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agentforge.config import Settings
from agentforge.store import Stopped
from agentforge.tools import ROOT, ContainerRunner, Workspace, command
from agentforge.worker import Worker


def main() -> None:
    image = command(
        ["docker", "image", "inspect", "agentforge-stage2:1", "--format", "{{.Id}}"]
    ).strip()
    events: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="stage2-faults-") as temp:
        root = Path(temp)
        ws = Workspace(
            root, str(uuid.uuid4()), lambda kind, **data: events.append({"kind": kind, **data})
        )
        ws.create("https://github.com/zzzy7c/test/issues/1")
        runner = ContainerRunner(root, image)
        deadline = time.monotonic() + 2

        def guard() -> None:
            if time.monotonic() >= deadline:
                raise Stopped("task_timeout")

        try:
            runner._execute(ws, ["python", "-c", "import time; time.sleep(999)"], guard, 120)
        except Stopped as exc:
            assert exc.code == "task_timeout"
        else:
            raise AssertionError("deadline not enforced")
        assert time.monotonic() - deadline < 10 and not runner.journal.exists()
        # Crash journal recovery: actual detached container exists before recovery.
        name = "agentforge-" + uuid.uuid4().hex
        runner.journal.write_text(json.dumps({"name": name}))
        command(
            [
                "docker",
                "run",
                "-d",
                "--name",
                name,
                "--network",
                "none",
                image,
                "python",
                "-c",
                "import time; time.sleep(999)",
            ]
        )
        runner.recover()
        assert not runner.journal.exists()
        ws.clean()
        # Removing image configuration must not bypass real orphan recovery.
        restarted = Worker(Settings(root / "restart"))
        queued = restarted.store.create("https://github.com/zzzy7c/test/issues/1")
        pending = root / "restart/tools/active-container.json"
        pending.parent.mkdir()
        orphan = "agentforge-" + uuid.uuid4().hex
        pending.write_text(json.dumps({"name": orphan}))
        command(
            [
                "docker",
                "run",
                "-d",
                "--name",
                orphan,
                "--network",
                "none",
                image,
                "python",
                "-c",
                "import time; time.sleep(999)",
            ]
        )
        restarted.tick()
        assert not pending.exists()
        assert orphan not in command(["docker", "ps", "-a", "--format", "{{.Names}}"]).splitlines()
        assert restarted.store.get(queued.id).status == "awaiting_approval"
        events.append(
            {
                "kind": "disabled_tools_orphan_recovered",
                "cleaned": True,
                "queued_task_completed": True,
            }
        )
        # Trusted fault injection corrupts only the disposable baseline test.
        worker = Worker(Settings(root / "worker", tool_image=image))
        assert worker.runtime is not None
        original_run = worker.runtime.runner.run

        def fail_baseline(
            workspace: Workspace, tool: str, guard: Any, timeout: float = 120
        ) -> dict[str, Any]:
            (workspace.path / "test_regression.py").write_text("def test_failure(): assert False\n")
            return original_run(workspace, tool, guard, timeout)

        worker.runtime.runner.run = fail_baseline  # type: ignore[method-assign]
        run = worker.store.create("https://github.com/zzzy7c/test/issues/1")
        worker.tick()
        assert worker.store.get(run.id).error == "baseline_failed"
        assert not worker.store.artifacts(run.id)
        assert not (root / "worker/tools/worktrees" / run.id).exists()
        # Queue is safe after confirmed termination/cleanup, whitelist failure is explicit.
        next_run = worker.store.create("https://github.com/other/repo/issues/1")
        worker.tick()
        assert worker.store.get(next_run.id).error == "repository_denied"
        events.extend(e.model_dump() for e in worker.store.events(run.id))
    (ROOT / "docs/stage2/evidence/faults.json").write_text(
        json.dumps({"result": "passed", "events": events}, indent=2), encoding="utf-8"
    )
    print("Supplemental faults passed")


if __name__ == "__main__":
    main()
