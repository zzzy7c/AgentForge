"""Prepare a real stage5 task; export evidence and stop before human approval."""

import json
import os
import re
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agentforge.config import Settings
from agentforge.worker import Worker


def main() -> int:
    if (
        os.environ.get("AGENTFORGE_PROVIDER") != "chat_completions"
        or not all(
            os.environ.get("AGENTFORGE_MODEL_" + k, "").strip() for k in ("URL", "MODEL", "KEY")
        )
        or not re.fullmatch(r"sha256:[a-f0-9]{64}", os.environ.get("AGENTFORGE_TOOL_IMAGE", ""))
    ):
        print("Real provider, model configuration and immutable tool image required", flush=True)
        return 2
    target = ROOT / "docs/stage5/evidence"
    target.mkdir(parents=True, exist_ok=True)
    data = ROOT / ".agentforge" / ("stage5-live-" + uuid.uuid4().hex)
    worker = Worker(Settings(data, tool_image=os.environ.get("AGENTFORGE_TOOL_IMAGE")))
    run = worker.store.create("https://github.com/zzzy7c/test/issues/2")
    manifest = {"data_dir": str(data), "run_id": run.id, "issue_url": run.issue_url}
    (target / "live-session.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print("Preparing", run.id, flush=True)
    worker.tick()
    result = worker.store.get(run.id)
    artifacts = worker.store.artifacts(run.id)
    report = {
        "run": result.model_dump(mode="json"),
        "events": [e.model_dump() for e in worker.store.events(run.id, limit=100)],
        "artifacts": [a.model_dump() for a in artifacts],
        "review": worker.store.review(run.id),
    }
    (target / "live-preapproval.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(result.status, result.error, flush=True)
    real = (
        result.provider == "chat_completions"
        and len(artifacts) == 4
        and all(a.content.get("simulated") is False for a in artifacts)
    )
    return 0 if result.status == "awaiting_approval" and real else 1


if __name__ == "__main__":
    raise SystemExit(main())
