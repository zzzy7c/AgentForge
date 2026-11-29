"""Private stage4 browser fixture; temporary business data, no external services."""

import json
import os
import sys
import tempfile
from pathlib import Path

import uvicorn

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agentforge.api import create_app
from agentforge.config import Settings
from agentforge.store import Store


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="agentforge-ui-") as folder:
        settings = Settings(Path(folder))
        app = create_app(settings)
        store = Store(settings.data_dir / "business.sqlite3")

        @app.post("/__fixture/reset")
        def reset_fixture() -> dict[str, str]:
            with store.transaction() as db:
                db.execute("DELETE FROM events")
                db.execute("DELETE FROM approvals")
                db.execute("DELETE FROM artifacts")
                db.execute("DELETE FROM runs")
            ready = store.create("https://github.com/zzzy7c/test/issues/1")
            assert store.claim("fixture", 30, 900) == ready.id
            for node in ("planner", "coder", "tester", "reviewer"):
                store.complete_node(
                    ready.id,
                    "fixture",
                    node,
                    {"simulated": True, "text": "<script>window.pwned=1</script>"},
                )
            store.finish(ready.id, "fixture")
            interrupted = store.create("https://github.com/zzzy7c/test/issues/2")
            assert store.claim("fixture", 30, 900) == interrupted.id
            store.complete_node(interrupted.id, "fixture", "planner", {"simulated": True})
            store.finish(interrupted.id, "fixture", "lease_lost")
            with store.transaction() as db:
                store._event(
                    db,
                    ready.id,
                    "untrusted",
                    text="<script>window.pwned=1</script>",
                    log="x" * 50000,
                )
            return {"ready": ready.id, "interrupted": interrupted.id}

        @app.post("/__fixture/recorded")
        def recorded_fixture() -> dict[str, str]:
            # Historical real evidence, not a new model run. Stress suffixes are synthetic.
            reset_fixture()
            evidence = json.loads(
                (Path(__file__).resolve().parents[1] / "docs/stage3/evidence/live.json").read_text(
                    encoding="utf-8"
                )
            )
            recorded = store.create("https://github.com/zzzy7c/test/issues/1")
            assert store.claim("recorded", 30, 900) == recorded.id
            for artifact in evidence["artifacts"]:
                content = artifact["content"]
                content["display_fixture"] = "historical real evidence with synthetic stress suffix"
                if artifact["node"] == "coder":
                    content["result"]["diff"] += (
                        "\n# synthetic display stress\n" + "x" * 50000 + "DIFF_END"
                    )
                if artifact["node"] == "tester":
                    content["result"]["regression"]["log"] += "\n" + "x" * 50000 + "LOG_END"
                store.complete_node(recorded.id, "recorded", artifact["node"], content)
            store.finish(recorded.id, "recorded")
            with store.transaction() as db:
                db.execute("UPDATE runs SET provider='chat_completions' WHERE id=?", (recorded.id,))
                usage = next(
                    event for event in evidence["events"] if event["kind"] == "model_usage"
                )
                store._event(db, recorded.id, "model_usage", **usage["data"])
            return {"recorded": recorded.id}

        uvicorn.run(
            app, host="127.0.0.1", port=int(os.environ.get("AGENTFORGE_BROWSER_TEST_PORT", "8000"))
        )


if __name__ == "__main__":
    main()
