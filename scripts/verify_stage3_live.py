"""Explicit live frozen-task acceptance, no publication."""

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agentforge.config import Settings
from agentforge.worker import Worker


def main() -> int:
    target = ROOT / "docs/stage3/evidence"
    target.mkdir(parents=True, exist_ok=True)
    if not all(os.environ.get("AGENTFORGE_MODEL_" + k) for k in ("URL", "MODEL", "KEY")):
        (target / "live.json").write_text(
            json.dumps({"status": "not_verified", "reason": "missing_model_configuration"})
        )
        return 2
    os.environ["AGENTFORGE_PROVIDER"] = "chat_completions"
    import uuid

    data = ROOT / ".agentforge" / ("stage3-live-" + uuid.uuid4().hex)
    worker = Worker(Settings(data, tool_image=os.environ.get("AGENTFORGE_TOOL_IMAGE")))
    run = worker.store.create("https://github.com/zzzy7c/test/issues/1")
    worker.tick()
    result = worker.store.get(run.id)
    report = {
        "run": result.model_dump(mode="json"),
        "events": [e.model_dump() for e in worker.store.events(run.id)],
        "artifacts": [a.model_dump() for a in worker.store.artifacts(run.id)],
    }
    (target / "live.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(result.status, result.error)
    return 0 if result.status == "awaiting_approval" else 1


if __name__ == "__main__":
    raise SystemExit(main())
