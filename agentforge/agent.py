"""Frozen-task workflow. Trusted tester, at most two repair rounds, no publication."""

import hashlib
import json
from typing import Any

from agentforge.model import ModelClient, ModelError, Patch, Plan, Review
from agentforge.policy import validate_source
from agentforge.store import Store
from agentforge.tools import BASE, ROOT, Runtime, ToolError, Workspace, command


def acceptance_command(source: str) -> list[str]:
    """Let pytest collect fixtures and parameterized cases from frozen source."""
    return [
        "python",
        "-c",
        "import sys,tempfile,pathlib,pytest;sys.path.insert(0,'/workspace');"
        "p=pathlib.Path(tempfile.mkdtemp())/'test_frozen.py';"
        + "p.write_text("
        + repr(source)
        + ",encoding='utf-8');"
        + "sys.exit(pytest.main(['-q','-p','no:cacheprovider',str(p)]))",
    ]


def execute(
    store: Store,
    run_id: str,
    owner: str,
    runtime: Runtime,
    workspace: Workspace,
    client: ModelClient,
    task_override: dict[str, Any] | None = None,
    strategy: str = "multi",
) -> None:
    if strategy not in {"multi", "single"}:
        raise ValueError("Unknown strategy")

    def guard() -> None:
        with store.transaction(timeout=0.5) as db:
            store.guard(db, run_id, owner)

    def event(kind: str, **data: Any) -> None:
        with store.transaction() as db:
            store.guard(db, run_id, owner)
            store._event(db, run_id, kind, **data)

    with store.transaction() as db:
        store.guard(db, run_id, owner)
        if db.execute(
            "SELECT 1 FROM events WHERE run_id=? AND kind='agent_started'", (run_id,)
        ).fetchone():
            raise ModelError("model_interrupted")
        db.execute("UPDATE runs SET provider='chat_completions' WHERE id=?", (run_id,))
        store._event(
            db,
            run_id,
            "agent_started",
            model=client.config["model"],
            base_sha=BASE,
            request_seconds=client.seconds,
            calls_limit=client.limit,
        )
    tasks = json.loads((ROOT / "docs/stage0/evidence/tasks.json").read_text())
    task = next(t for t in tasks if t["issue_url"] == store.get(run_id).issue_url)
    task = task_override or task
    test = ROOT / task["acceptance_test"]
    if hashlib.sha256(test.read_bytes()).hexdigest() != task["acceptance_sha256"]:
        raise ToolError("baseline_mismatch")
    context: dict[str, Any] = {
        "issue": (ROOT / task["issue_input"]).read_text(encoding="utf-8"),
        "base_sha": BASE,
        "app.py": workspace.read("app.py"),
        "test_regression.py": workspace.read("test_regression.py"),
    }
    try:
        plan = (
            client.ask(Plan, context, guard)
            if strategy == "multi"
            else {"steps": ["Direct patch with deterministic test feedback"], "acceptance": []}
        )
        event("agent_plan", result=plan)
        context["plan"] = plan
        for attempt in range(3):
            context["app.py"] = workspace.read("app.py")
            patch = client.ask(Patch, context, guard)
            event("agent_patch_proposed", attempt=attempt, patch=patch)
            if patch["path"] != "app.py":
                raise ModelError("model_tool_denied")
            source = workspace.read("app.py")
            if not patch["before"] or source.count(patch["before"]) != 1:
                raise ModelError("model_patch_denied")
            candidate = source.replace(patch["before"], patch["after"])
            validate_source(candidate, command(["git", "show", BASE + ":app.py"], workspace.path))
            workspace.patch(name=patch["path"], before=patch["before"], after=patch["after"])
            diff = workspace.diff()
            checks = {
                name: runtime.runner.run(workspace, name, guard) for name in ("regression", "lint")
            }
            checks["acceptance"] = runtime.runner._execute(
                workspace,
                acceptance_command(test.read_text(encoding="utf-8")),
                guard,
                120,
            )
            passed = all(result["exit_code"] == 0 for result in checks.values())
            event("agent_verification", attempt=attempt, **diff, checks=checks)
            review = (
                client.ask(
                    Review,
                    {**context, "app.py": workspace.read("app.py"), "diff": diff, "checks": checks},
                    guard,
                )
                if strategy == "multi"
                else {"approved": passed, "reason": "Deterministic checks only"}
            )
            event(
                "agent_attempt", attempt=attempt, patch=patch, **diff, checks=checks, review=review
            )
            if passed and review["approved"] and diff["diff"]:
                for node_name, result in (
                    ("planner", plan),
                    ("coder", diff),
                    ("tester", checks),
                    ("reviewer", review),
                ):
                    store.complete_node(
                        run_id,
                        owner,
                        node_name,
                        {"simulated": False, "result": result, "base_sha": BASE},
                    )
                return
            context["feedback"] = {"checks": checks, "review": review}
        raise ModelError("repair_exhausted")
    finally:
        # Usage evidence survives cancellation, but is still fenced by owner and lease.
        import time

        with store.transaction(timeout=0.5) as db:
            row = store._row(db, run_id)
            if row["owner"] == owner and row["lease_until"] > time.time():
                store._event(db, run_id, "model_usage", calls=client.calls, records=client.records)
