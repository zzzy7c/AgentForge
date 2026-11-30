import logging
import os
import sqlite3
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver
from langsmith import tracing_context

from agentforge.agent import execute as execute_agent
from agentforge.config import Settings
from agentforge.model import ModelClient, ModelError
from agentforge.provider import FakeProvider, Provider
from agentforge.store import Stopped, Store
from agentforge.tools import ContainerRunner, Runtime, ToolError
from agentforge.workflow import build_graph

logger = logging.getLogger(__name__)


@contextmanager
def execution_lock(path: Path) -> Iterator[bool]:
    """OS lock fences checkpoint writes as well as business writes across processes.

    Never unlink this file: all workers must lock the same inode. A killed process
    releases the lock automatically; a live stalled worker retains exclusivity.
    """
    with path.open("a+b") as handle:
        handle.seek(0, os.SEEK_END)
        if handle.tell() == 0:
            handle.write(b"0")
            handle.flush()
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)  # type: ignore[attr-defined]
        except OSError:
            yield False
            return
        try:
            yield True
        finally:
            handle.seek(0)
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)  # type: ignore[attr-defined]


class Worker:
    def __init__(self, settings: Settings, provider: Provider | None = None):
        settings.prepare()
        self.settings = settings
        self.store = Store(settings.data_dir / "business.sqlite3")
        self.provider = provider or FakeProvider()
        self.owner = str(uuid.uuid4())
        self.agent_executor = execute_agent
        self.runtime = (
            Runtime(settings.data_dir / "tools", settings.tool_image)
            if settings.tool_image
            else None
        )

    def tick(self) -> bool:
        with execution_lock(self.settings.data_dir / "worker.lock") as acquired:
            if not acquired:
                return False
            if (self.settings.data_dir / "active-model.json").exists():
                self.store.mark_model_cleanup_unconfirmed()
                raise ModelError("cleanup_unconfirmed")
            # Recovery is mandatory even if tool configuration was removed on restart.
            ContainerRunner(self.settings.data_dir / "tools").recover()
            run_id = self.store.claim(
                self.owner, self.settings.lease_seconds, self.settings.task_seconds
            )
            if run_id is None:
                return False
            stop = threading.Event()

            def heartbeat() -> None:
                while not stop.wait(self.settings.lease_seconds / 3):
                    try:
                        if not self.store.heartbeat(
                            run_id, self.owner, self.settings.lease_seconds
                        ):
                            return
                    except sqlite3.Error:
                        # Lease fencing rejects later writes when renewal is unavailable.
                        return

            thread = threading.Thread(target=heartbeat, daemon=True)
            thread.start()
            workspace = None
            try:
                mode = os.environ.get("AGENTFORGE_PROVIDER", "fake")
                binding_error = self.store.bind_provider(run_id, self.owner, mode)
                if binding_error:
                    raise ModelError(binding_error)
                if self.runtime:
                    workspace = self.runtime.prepare(self.store, run_id, self.owner)
                with (
                    tracing_context(enabled=False),
                    SqliteSaver.from_conn_string(
                        str(self.settings.data_dir / "checkpoints.sqlite3")
                    ) as saver,
                ):
                    if mode == "chat_completions":
                        if workspace is None or self.runtime is None:
                            raise ModelError("model_configuration")
                        config_model = {
                            k: os.environ.get("AGENTFORGE_MODEL_" + k.upper(), "")
                            for k in ("url", "key", "model")
                        }
                        if not all(config_model.values()):
                            raise ModelError("model_configuration")
                        self.agent_executor(
                            self.store,
                            run_id,
                            self.owner,
                            self.runtime,
                            workspace,
                            ModelClient(
                                config_model, journal=self.settings.data_dir / "active-model.json"
                            ),
                        )
                        workspace.clean()
                        workspace = None
                        self.store.finish(run_id, self.owner)
                        return True
                    graph = build_graph(self.store, self.provider, self.owner, saver)
                    config = {"configurable": {"thread_id": run_id}}
                    snapshot = graph.get_state(config)
                    if snapshot.values:
                        # Pending writes can make snapshot.next empty even when a
                        # checkpoint commit failed. Let LangGraph reconcile them;
                        # a fully completed graph performs no node calls on resume.
                        graph.invoke(None, config, durability="sync")
                    else:
                        graph.invoke({"run_id": run_id, "last_node": ""}, config, durability="sync")
                    if workspace:
                        with self.store.transaction() as db:
                            self.store.guard(db, run_id, self.owner)
                            self.store._event(db, run_id, "workspace_diff", **workspace.diff())
                        workspace.clean()
                        workspace = None
                    self.store.finish(run_id, self.owner)
            except Exception as exc:  # noqa: BLE001 -- task-level failure isolation
                # Do not persist exception messages: future providers may include secrets.
                code = (
                    exc.code
                    if isinstance(exc, (Stopped, ToolError, ModelError))
                    else "storage_error"
                    if isinstance(exc, sqlite3.Error)
                    else "node_error"
                )
                try:
                    if workspace and self.runtime and not self.runtime.runner.journal.exists():
                        workspace.clean()
                    self.store.finish(run_id, self.owner, code)
                except sqlite3.Error:
                    # Storage may be unavailable. Leave the lease to expire; never
                    # fabricate success, expose raw exceptions, or retry side effects.
                    logger.error("Task storage unavailable; run_id=%s", run_id)
            finally:
                stop.set()
                thread.join()
            return True


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    worker = Worker(Settings.from_env())
    stop = threading.Event()
    logger.info(
        "Worker started; provider=%s",
        "chat_completions"
        if os.environ.get("AGENTFORGE_PROVIDER") == "chat_completions"
        else "fake",
    )
    try:
        while True:
            if not worker.tick():
                stop.wait(worker.settings.poll_seconds)
    except KeyboardInterrupt:
        logger.info("Worker stopped")


if __name__ == "__main__":
    main()
