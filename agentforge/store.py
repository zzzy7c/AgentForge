import hashlib
import json
import sqlite3
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, cast

from agentforge.models import Artifact, Event, Run


class Conflict(Exception):
    pass


class Stopped(Exception):
    def __init__(self, code: str):
        if code not in {"lease_lost", "cancelled", "task_timeout"}:
            raise ValueError("Unknown stop code")
        self.code = code
        super().__init__(code)


ERROR_CODES = {
    "model_auth",
    "model_retry",
    "model_context",
    "model_rejected",
    "model_timeout",
    "model_invalid",
    "model_budget",
    "model_tool_denied",
    "model_patch_denied",
    "model_interrupted",
    "model_configuration",
    "repair_exhausted",
    "lease_lost",
    "cancelled",
    "task_timeout",
    "node_error",
    "storage_error",
    "tool_error",
    "tool_timeout",
    "cleanup_unconfirmed",
    "baseline_failed",
    "repository_denied",
    "baseline_mismatch",
}


class Store:
    def __init__(self, path: Path):
        self.path = path
        with self.transaction() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS runs (
                    id TEXT PRIMARY KEY, issue_url TEXT NOT NULL,
                    status TEXT NOT NULL, node TEXT, cancel_requested INTEGER NOT NULL DEFAULT 0,
                    created_at REAL NOT NULL, updated_at REAL NOT NULL,
                    owner TEXT, lease_until REAL, deadline REAL, error TEXT,
                    provider TEXT NOT NULL DEFAULT 'fake');
                CREATE TABLE IF NOT EXISTS approvals (
                    run_id TEXT PRIMARY KEY REFERENCES runs(id), digest TEXT NOT NULL,
                    approved INTEGER NOT NULL, actor TEXT NOT NULL, created_at REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS events (
                    run_id TEXT NOT NULL REFERENCES runs(id), seq INTEGER NOT NULL,
                    kind TEXT NOT NULL, node TEXT, created_at REAL NOT NULL, data TEXT NOT NULL,
                    PRIMARY KEY(run_id, seq));
                CREATE TABLE IF NOT EXISTS artifacts (
                    run_id TEXT NOT NULL REFERENCES runs(id), node TEXT NOT NULL,
                    kind TEXT NOT NULL, content TEXT NOT NULL, sha256 TEXT NOT NULL,
                    created_at REAL NOT NULL, PRIMARY KEY(run_id, node));
                CREATE UNIQUE INDEX IF NOT EXISTS one_running ON runs((1))
                    WHERE status IN ('running', 'publishing');
            """)

    @contextmanager
    def transaction(self, timeout: float = 10) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=timeout)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def _row(self, db: sqlite3.Connection, run_id: str) -> sqlite3.Row:
        row = db.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
        if row is None:
            raise KeyError(run_id)
        return cast(sqlite3.Row, row)

    def _event(
        self, db: sqlite3.Connection, run_id: str, kind: str, node: str | None = None, **data: Any
    ) -> None:
        db.execute(
            """INSERT INTO events VALUES (?,
            (SELECT COALESCE(MAX(seq),0)+1 FROM events WHERE run_id=?),?,?,?,?)""",
            (run_id, run_id, kind, node, time.time(), json.dumps(data)),
        )

    def create(self, issue_url: str) -> Run:
        run_id, now = str(uuid.uuid4()), time.time()
        with self.transaction() as db:
            db.execute(
                "INSERT INTO runs(id,issue_url,status,created_at,updated_at) VALUES(?,?,?,?,?)",
                (run_id, issue_url, "queued", now, now),
            )
            self._event(db, run_id, "queued", offline=True)
        return self.get(run_id)

    def get(self, run_id: str) -> Run:
        with self.transaction() as db:
            return Run.model_validate(dict(self._row(db, run_id)))

    def list_runs(self, limit: int = 100, offset: int = 0) -> list[Run]:
        with self.transaction() as db:
            return [
                Run.model_validate(dict(row))
                for row in db.execute(
                    "SELECT * FROM runs ORDER BY created_at DESC, id LIMIT ? OFFSET ?",
                    (limit, offset),
                )
            ]

    def events(self, run_id: str, after: int = 0, limit: int = 100) -> list[Event]:
        with self.transaction() as db:
            self._row(db, run_id)
            return [
                Event(**{**dict(row), "data": json.loads(row["data"])})
                for row in db.execute(
                    "SELECT * FROM events WHERE run_id=? AND seq>? ORDER BY seq LIMIT ?",
                    (run_id, after, limit),
                )
            ]

    def artifacts(self, run_id: str) -> list[Artifact]:
        with self.transaction() as db:
            self._row(db, run_id)
            return [
                Artifact(**{**dict(row), "content": json.loads(row["content"])})
                for row in db.execute(
                    "SELECT * FROM artifacts WHERE run_id=? ORDER BY created_at", (run_id,)
                )
            ]

    def _review(self, db: sqlite3.Connection, run_id: str) -> dict[str, Any]:
        row = self._row(db, run_id)
        artifacts = [
            dict(item)
            for item in db.execute(
                "SELECT node,content,sha256 FROM artifacts WHERE run_id=? ORDER BY node", (run_id,)
            )
        ]
        digest = hashlib.sha256(
            json.dumps([row["issue_url"], artifacts], sort_keys=True, ensure_ascii=False).encode()
        ).hexdigest()
        approval = db.execute("SELECT * FROM approvals WHERE run_id=?", (run_id,)).fetchone()
        return {
            "digest": digest,
            "artifacts": [
                {"node": item["node"], "content": json.loads(item["content"])} for item in artifacts
            ],
            "approval": dict(approval) if approval and approval["digest"] == digest else None,
        }

    def review(self, run_id: str) -> dict[str, Any]:
        with self.transaction() as db:
            return self._review(db, run_id)

    def decide(self, run_id: str, digest: str, approved: bool) -> Run:
        with self.transaction() as db:
            row = self._row(db, run_id)
            if row["status"] != "awaiting_approval" or row["cancel_requested"]:
                raise Conflict("Task is not awaiting approval")
            review = self._review(db, run_id)
            if digest != review["digest"]:
                raise Conflict("Artifacts changed; reload before approval")
            db.execute(
                "INSERT OR REPLACE INTO approvals VALUES(?,?,?,?,?)",
                (run_id, digest, int(approved), "local-user", time.time()),
            )
            self._event(db, run_id, "approved" if approved else "rejected", digest=digest)
            if not approved:
                db.execute(
                    "UPDATE runs SET status='cancelled',cancel_requested=1,updated_at=? WHERE id=?",
                    (time.time(), run_id),
                )
        return self.get(run_id)

    def cancel(self, run_id: str) -> Run:
        with self.transaction() as db:
            row = self._row(db, run_id)
            if row["status"] not in ("queued", "running", "needs_attention", "awaiting_approval"):
                raise Conflict("Task cannot be cancelled in this state")
            if not row["cancel_requested"]:
                status = "running" if row["status"] == "running" else "cancelled"
                db.execute(
                    "UPDATE runs SET cancel_requested=1,status=?,error=?,updated_at=? WHERE id=?",
                    (status, "cancelled" if status == "cancelled" else None, time.time(), run_id),
                )
                self._event(
                    db,
                    run_id,
                    "cancel_requested" if status == "running" else "cancelled",
                    reason="cancelled",
                )
        return self.get(run_id)

    def resume(self, run_id: str) -> Run:
        with self.transaction() as db:
            row = self._row(db, run_id)
            if row["status"] != "needs_attention" or row["cancel_requested"]:
                raise Conflict("Only an interrupted task can be resumed")
            db.execute(
                "UPDATE runs SET status='queued',error=NULL,updated_at=? WHERE id=?",
                (time.time(), run_id),
            )
            self._event(db, run_id, "resumed")
        return self.get(run_id)

    def claim(self, owner: str, lease: float, timeout: float) -> str | None:
        now = time.time()
        with self.transaction() as db:
            for row in db.execute(
                "SELECT * FROM runs WHERE status='running' AND lease_until<=?", (now,)
            ).fetchall():
                status = "cancelled" if row["cancel_requested"] else "needs_attention"
                db.execute(
                    "UPDATE runs SET status=?,error=?,owner=NULL,lease_until=NULL,updated_at=? WHERE id=?",
                    (
                        status,
                        "cancelled" if status == "cancelled" else "lease_lost",
                        now,
                        row["id"],
                    ),
                )
                self._event(
                    db,
                    row["id"],
                    status,
                    reason="cancelled" if status == "cancelled" else "lease_lost",
                )
            if db.execute("SELECT 1 FROM runs WHERE status IN ('running','publishing')").fetchone():
                return None
            row = db.execute(
                "SELECT id FROM runs WHERE status='queued' ORDER BY created_at,id LIMIT 1"
            ).fetchone()
            if row is None:
                return None
            run_id = str(row["id"])
            db.execute(
                """UPDATE runs SET status='running',owner=?,lease_until=?,deadline=?,updated_at=?
                          WHERE id=?""",
                (owner, now + lease, now + timeout, now, run_id),
            )
            self._event(db, run_id, "running")
            return run_id

    def bind_provider(self, run_id: str, owner: str, selected: str) -> str | None:
        """Bind before any work; existing real execution is never automatically replayed."""
        with self.transaction() as db:
            row = self.guard(db, run_id, owner)
            if selected not in {"fake", "chat_completions"}:
                return "model_configuration"
            started = db.execute(
                "SELECT 1 FROM events WHERE run_id=? AND kind='agent_started'", (run_id,)
            ).fetchone()
            bound = db.execute(
                "SELECT 1 FROM events WHERE run_id=? AND kind='provider_bound'", (run_id,)
            ).fetchone()
            artifacts = db.execute("SELECT 1 FROM artifacts WHERE run_id=?", (run_id,)).fetchone()
            # Include pre-binding stage1/3 databases, whose provider defaults to fake.
            if row["provider"] == "chat_completions" or started:
                return "model_interrupted"
            if (bound or artifacts) and row["provider"] != selected:
                return "model_configuration"
            if not bound:
                db.execute("UPDATE runs SET provider=? WHERE id=?", (selected, run_id))
                self._event(db, run_id, "provider_bound", provider=selected)
        return None

    def mark_model_cleanup_unconfirmed(self) -> None:
        """Caller holds worker.lock, but cannot confirm the old request has stopped.

        Fence business writes and expose the interruption without claiming new work.
        The persistent request journal must remain intact.
        """
        with self.transaction() as db:
            for row in db.execute("SELECT * FROM runs WHERE status='running'").fetchall():
                db.execute(
                    """UPDATE runs SET status='needs_attention',error='cleanup_unconfirmed',
                    owner=NULL,lease_until=NULL,updated_at=? WHERE id=?""",
                    (time.time(), row["id"]),
                )
                self._event(
                    db, row["id"], "needs_attention", row["node"], reason="cleanup_unconfirmed"
                )

    def heartbeat(self, run_id: str, owner: str, lease: float) -> bool:
        with self.transaction() as db:
            now = time.time()
            return (
                db.execute(
                    """UPDATE runs SET lease_until=? WHERE id=? AND owner=?
                AND status='running' AND lease_until>?""",
                    (now + lease, run_id, owner, now),
                ).rowcount
                == 1
            )

    def guard(self, db: sqlite3.Connection, run_id: str, owner: str) -> sqlite3.Row:
        row = self._row(db, run_id)
        if row["status"] != "running" or row["owner"] != owner or row["lease_until"] <= time.time():
            raise Stopped("lease_lost")
        if row["cancel_requested"]:
            raise Stopped("cancelled")
        if row["deadline"] <= time.time():
            raise Stopped("task_timeout")
        return row

    def boundary(self, run_id: str, owner: str, node: str) -> dict[str, Any] | None:
        with self.transaction() as db:
            self.guard(db, run_id, owner)
            row = db.execute(
                "SELECT content FROM artifacts WHERE run_id=? AND node=?", (run_id, node)
            ).fetchone()
            if row:
                return dict(json.loads(row["content"]))
            db.execute(
                "UPDATE runs SET node=?,updated_at=? WHERE id=?", (node, time.time(), run_id)
            )
            return None

    def complete_node(self, run_id: str, owner: str, node: str, result: dict[str, Any]) -> None:
        content = json.dumps(result, sort_keys=True, ensure_ascii=False)
        with self.transaction() as db:
            self.guard(db, run_id, owner)
            inserted = db.execute(
                "INSERT OR IGNORE INTO artifacts VALUES(?,?,?,?,?,?)",
                (
                    run_id,
                    node,
                    "node_result" if not result.get("simulated", True) else "fake_result",
                    content,
                    hashlib.sha256(content.encode()).hexdigest(),
                    time.time(),
                ),
            ).rowcount
            if inserted:
                self._event(
                    db, run_id, "node_completed", node, simulated=result.get("simulated", True)
                )

    def finish(self, run_id: str, owner: str, error: str | None = None) -> None:
        if error is not None and error not in ERROR_CODES:
            raise ValueError("Unknown error code")
        with self.transaction() as db:
            row = self._row(db, run_id)
            if row["owner"] != owner or row["status"] != "running":
                return
            if row["lease_until"] <= time.time():
                return
            if error == "cleanup_unconfirmed":
                status = "needs_attention"
            elif row["cancel_requested"]:
                status, error = "cancelled", "cancelled"
            elif error in {"lease_lost", "storage_error"}:
                status = "needs_attention"
            elif error or row["deadline"] <= time.time():
                status, error = "failed", error or "task_timeout"
            else:
                count = db.execute(
                    "SELECT count(*) FROM artifacts WHERE run_id=?", (run_id,)
                ).fetchone()[0]
                if count != 4:
                    raise Conflict("All four node results are required")
                status = "awaiting_approval"
            db.execute(
                """UPDATE runs SET status=?,error=?,owner=NULL,lease_until=NULL,updated_at=?
                          WHERE id=?""",
                (status, error, time.time(), run_id),
            )
            self._event(db, run_id, status, row["node"], error=error)
