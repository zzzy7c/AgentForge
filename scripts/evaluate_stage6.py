"""Stage6: offline red/green references or explicit real 60-run comparison."""

import argparse
import functools
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agentforge.agent import execute
from agentforge.config import Settings
from agentforge.evaluation import evaluation_session, load_tasks, summarize
from agentforge.model import ModelError
from agentforge.worker import Worker


def offline(target: Path) -> int:
    results = []
    for task in load_tasks():
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            source = (ROOT / "fixtures/demo/app.py").read_text()
            shutil.copyfile(ROOT / task["acceptance_test"], folder / "test_frozen.py")
            shutil.copyfile(
                ROOT / "fixtures/demo/test_regression.py", folder / "test_regression.py"
            )
            codes = []
            for fixed in (False, True):
                candidate = source
                if fixed:
                    if 0 in task["reference_fixes"]:
                        candidate = candidate.replace("{name}!", "{name.strip()}!")
                    if 1 in task["reference_fixes"]:
                        candidate = candidate.replace("value + value", "value * value")
                    if 2 in task["reference_fixes"]:
                        candidate = candidate.replace(
                            "import FastAPI", "import FastAPI, Query"
                        ).replace("limit: int = 10", "limit: int = Query(10, ge=1, le=100)")
                (folder / "app.py").write_text(candidate, encoding="utf-8")
                shutil.rmtree(folder / "__pycache__", ignore_errors=True)
                proc = subprocess.run(
                    [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"],
                    cwd=folder,
                    capture_output=True,
                    text=True,
                    timeout=120,
                    check=False,
                )
                codes.append(proc.returncode)
                (target / f"{task['id']}-{fixed}.txt").write_text(
                    proc.stdout + proc.stderr, encoding="utf-8"
                )
            results.append(
                {
                    "id": task["id"],
                    "before": codes[0],
                    "reference": codes[1],
                    "passed": codes == [1, 0],
                }
            )
    (target / "offline.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    return int(not all(r["passed"] for r in results))


def live(target: Path) -> int:
    if (
        os.environ.get("AGENTFORGE_PROVIDER") != "chat_completions"
        or not all(
            os.environ.get("AGENTFORGE_MODEL_" + k, "").strip() for k in ("URL", "MODEL", "KEY")
        )
        or not re.fullmatch(r"sha256:[a-f0-9]{64}", os.environ.get("AGENTFORGE_TOOL_IMAGE", ""))
    ):
        print("Real provider, model credentials and immutable Docker image required")
        return 2
    try:
        with evaluation_session(ROOT / ".agentforge") as batch:
            return live_batch(target, batch)
    except ModelError as exc:
        print(exc.code, flush=True)
        return 1


def live_batch(target: Path, batch: Path) -> int:
    tasks = load_tasks()
    rows: list[dict[str, Any]] = []
    config: dict[str, Any] = {
        "model": os.environ["AGENTFORGE_MODEL_MODEL"],
        "endpoint_sha256": hashlib.sha256(os.environ["AGENTFORGE_MODEL_URL"].encode()).hexdigest(),
        "image": os.environ["AGENTFORGE_TOOL_IMAGE"],
        "source_sha256": {
            name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
            for name in (
                "agentforge/model.py",
                "agentforge/agent.py",
                "agentforge/policy.py",
                "agentforge/evaluation.py",
                "scripts/evaluate_stage6.py",
            )
        },
        "calls_limit": 30,
        "repairs_limit": 2,
        "task_seconds": 900,
        "request_seconds": 30,
        "dataset": hashlib.sha256((ROOT / "docs/stage6/dataset.json").read_bytes()).hexdigest(),
    }
    (target / "config.json").write_text(json.dumps(config, indent=2), encoding="utf-8")
    for repeat in range(3):
        for task in tasks:
            for strategy in ("multi", "single") if repeat % 2 == 0 else ("single", "multi"):
                key = f"{task['id']}-{strategy}-{repeat}"
                worker = Worker(Settings(batch / key, tool_image=config["image"]))
                worker.agent_executor = functools.partial(
                    execute, task_override=task, strategy=strategy
                )
                run = worker.store.create(task["issue_url"])
                started = time.monotonic()
                worker.tick()
                run = worker.store.get(run.id)
                events = [e.model_dump() for e in worker.store.events(run.id, limit=1000)]
                artifacts = [a.model_dump() for a in worker.store.artifacts(run.id)]
                attempts = [e for e in events if e["kind"] == "agent_verification"]
                usage = [
                    u for e in events if e["kind"] == "model_usage" for u in e["data"]["records"]
                ]
                row = {
                    "task": task["id"],
                    "strategy": strategy,
                    "repeat": repeat,
                    "seconds": time.monotonic() - started,
                    "success": run.status == "awaiting_approval" and len(artifacts) == 4,
                    "reason": run.error,
                    "attempts": len(attempts),
                    "usage": usage,
                    "run_id": run.id,
                }
                rows.append(row)
                (target / (key + ".json")).write_text(
                    json.dumps(
                        {
                            "result": row,
                            "run": run.model_dump(mode="json"),
                            "events": events,
                            "artifacts": artifacts,
                        },
                        indent=2,
                    ),
                    encoding="utf-8",
                )
                (target / "results.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
                (target / "metrics.json").write_text(
                    json.dumps(summarize(rows), indent=2), encoding="utf-8"
                )
                if run.error == "cleanup_unconfirmed":
                    raise ModelError("cleanup_unconfirmed")
    # Conservative delivery gate: six distinct tasks pass all three repetitions.
    successful_tasks = [
        task["id"]
        for task in tasks
        if sum(r["success"] for r in rows if r["task"] == task["id"] and r["strategy"] == "multi")
        == 3
    ]
    acceptance = {
        "complete": len(rows) == 60,
        "multi_tasks_passing_all_repeats": successful_tasks,
        "six_task_gate": len(rows) == 60 and len(successful_tasks) >= 6,
    }
    (target / "acceptance.json").write_text(json.dumps(acceptance, indent=2), encoding="utf-8")
    return 0 if acceptance["six_task_gate"] else 1


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--evidence", type=Path, required=True)
    args = parser.parse_args()
    if not __debug__:
        raise RuntimeError("Optimization forbidden")
    args.evidence.mkdir(parents=True, exist_ok=False)
    return live(args.evidence) if args.live else offline(args.evidence)


if __name__ == "__main__":
    raise SystemExit(main())
