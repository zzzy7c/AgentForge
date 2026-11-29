"""Private offline stage3 process fixture; trusted tester is simulated, requests are real HTTP."""

import sys
from pathlib import Path
from typing import Any

from agentforge.config import Settings
from agentforge.tools import Runtime, Workspace
from agentforge.worker import Worker


class FixtureRunner:
    def __init__(self, root: Path):
        self.journal = root / "active-container.json"

    def run(self, *args: Any) -> dict[str, Any]:
        return {"exit_code": 0, "log": "offline tester fixture"}

    def _execute(self, *args: Any) -> dict[str, Any]:
        return {"exit_code": 0, "log": "offline independent tester fixture"}


class FixtureRuntime(Runtime):
    def __init__(self, root: Path):
        self.root = root
        self.runner = FixtureRunner(root)  # type: ignore[assignment]

    def prepare(self, store: Any, run_id: str, owner: str) -> Workspace:
        workspace = Workspace(self.root, run_id, lambda *a, **kw: None)
        workspace.create(store.get(run_id).issue_url)
        return workspace


def main() -> None:
    worker = Worker(Settings(Path(sys.argv[1]), task_seconds=float(sys.argv[2])))
    worker.runtime = FixtureRuntime(Path(sys.argv[1]) / "tools")
    worker.tick()
    from dataclasses import replace

    worker.settings = replace(worker.settings, task_seconds=30)
    worker.tick()


if __name__ == "__main__":
    main()
