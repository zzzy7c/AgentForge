"""Frozen evaluation inputs and honest aggregation (never publishes)."""

import hashlib
import json
import math
import statistics
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from agentforge.model import ModelError
from agentforge.tools import BASE, ROOT
from agentforge.worker import execution_lock


def load_tasks() -> list[dict[str, Any]]:
    tasks: list[dict[str, Any]] = json.loads((ROOT / "docs/stage6/dataset.json").read_text())[
        "tasks"
    ]
    if len(tasks) != 10 or len({t["id"] for t in tasks}) != 10:
        raise ValueError("Expected ten unique tasks")
    for task in tasks:
        if task["base_sha"] != BASE:
            raise ValueError("Baseline mismatch")
        for field, digest in (
            ("issue_input", "issue_sha256"),
            ("acceptance_test", "acceptance_sha256"),
        ):
            path = (ROOT / task[field]).resolve()
            if not path.is_relative_to(ROOT / "docs/stage6/tasks"):
                raise ValueError("Task path denied")
            if hashlib.sha256(path.read_bytes()).hexdigest() != task[digest]:
                raise ValueError("Frozen input mismatch")
    return tasks


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    result = {}
    for strategy in ("multi", "single"):
        group = [r for r in rows if r["strategy"] == strategy]
        durations = sorted(r["seconds"] for r in group)
        records = [u for r in group for u in r["usage"]]
        known = [u["usage"] for u in records if isinstance(u.get("usage"), dict)]
        total_known = [u["total_tokens"] for u in known if "total_tokens" in u]
        successes = [r for r in group if r["success"]]
        result[strategy] = {
            "successes": len(successes),
            "total": len(group),
            "first_pass_rate": sum(r["success"] and r["attempts"] == 1 for r in group) / len(group)
            if group
            else None,
            "mean_repairs": statistics.mean(max(0, r["attempts"] - 1) for r in group)
            if group
            else None,
            "median_seconds": statistics.median(durations) if durations else None,
            "p95_seconds": durations[math.ceil(len(durations) * 0.95) - 1] if durations else None,
            "known_total_tokens": sum(total_known) if total_known else None,
            "missing_usage_ratio": (len(records) - len(total_known)) / len(records)
            if records
            else None,
            "estimated_cost": None,
            "failure_reasons": {
                reason: sum(r["reason"] == reason for r in group)
                for reason in sorted({r["reason"] for r in group if not r["success"]})
            },
        }
    return result


@contextmanager
def evaluation_session(data_root: Path) -> Iterator[Path]:
    """Fence all live batches, retaining crash/uncertain-stop evidence across restarts."""
    control = data_root / "stage6-control"
    control.mkdir(parents=True, exist_ok=True)
    with execution_lock(control / "evaluation.lock") as acquired:
        if not acquired:
            raise ModelError("evaluation_busy")
        journal = control / "active-batch.json"
        if journal.exists():
            raise ModelError("cleanup_unconfirmed")
        # Include batches created before the shared fence was introduced.
        for pattern in ("stage6-*/*/active-model.json", "stage6-*/*/tools/active-container.json"):
            if any(data_root.glob(pattern)):
                raise ModelError("cleanup_unconfirmed")
        batch = data_root / ("stage6-" + uuid.uuid4().hex)
        # Record before any Worker/model/container can start. Partial writes also fence.
        with journal.open("x", encoding="utf-8") as handle:
            json.dump({"batch": str(batch), "state": "batch_active"}, handle)
        # Exceptions, interrupts and OS termination intentionally retain the journal.
        yield batch
        if any(batch.glob("*/active-model.json")) or any(
            batch.glob("*/tools/active-container.json")
        ):
            raise ModelError("cleanup_unconfirmed")
        journal.unlink()
