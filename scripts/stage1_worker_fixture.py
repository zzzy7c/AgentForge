"""Private subprocess fixture; fault controls are never exposed by the API."""

import argparse
import time
from pathlib import Path
from typing import Any

from langgraph.checkpoint.sqlite import SqliteSaver

from agentforge.config import Settings
from agentforge.provider import FakeProvider
from agentforge.store import Store
from agentforge.worker import Worker


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode")
    parser.add_argument("directory", type=Path)
    parser.add_argument("--lease", type=float, default=2)
    args = parser.parse_args()
    directory = args.directory

    def park() -> None:
        (directory / "ready").write_text(args.mode)
        until = time.monotonic() + 90
        while time.monotonic() < until:
            if (directory / "release").exists():
                return
            time.sleep(0.02)
        raise TimeoutError("fixture deadline")

    class Provider(FakeProvider):
        def execute(self, node: str, issue_url: str) -> dict[str, Any]:
            if node == "coder" and args.mode == "after_checkpoint":
                park()
            with (directory / "calls").open("a") as output:
                output.write(node + "\n")
            if node == "coder" and args.mode in {"node", "cancel"}:
                park()
            return super().execute(node, issue_url)

    class FaultStore(Store):
        def _event(
            self, db: Any, run_id: str, kind: str, node: str | None = None, **data: Any
        ) -> None:
            super()._event(db, run_id, kind, node, **data)
            if args.mode == "before_commit" and kind == "node_completed" and node == "planner":
                park()  # transaction still uncommitted, process kill tests atomicity

        def complete_node(self, run_id: str, owner: str, node: str, result: dict[str, Any]) -> None:
            super().complete_node(run_id, owner, node, result)
            if args.mode == "after_business" and node == "planner":
                park()  # graph cannot persist its checkpoint until this returns

        def finish(self, run_id: str, owner: str, error: str | None = None) -> None:
            if args.mode == "before_finish" and error is None:
                park()
            super().finish(run_id, owner, error)

    # Keep reference to imported saver so the fixture imports the same installed
    # checkpoint package as production. No fault hooks exist in production code.
    assert SqliteSaver is not None
    worker = Worker(Settings(directory, lease_seconds=args.lease), Provider())
    worker.store = FaultStore(directory / "business.sqlite3")
    worker.tick()


if __name__ == "__main__":
    main()
