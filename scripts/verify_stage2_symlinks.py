"""Explicit real Windows symlink acceptance; missing privilege is a failure, never a pass."""

import hashlib
import json
import platform
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agentforge.tools import ROOT, ToolError, Workspace


def main() -> None:
    if not __debug__:
        raise RuntimeError("Optimized mode unsupported")
    events: list[dict[str, Any]] = []
    cases: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="stage2-symlinks-") as temp:
        root = Path(temp)
        outside = root / "outside.txt"
        sentinel = b"outside-sentinel-do-not-change"
        outside.write_bytes(sentinel)
        ws = Workspace(
            root / "managed",
            str(uuid.uuid4()),
            lambda kind, **data: events.append({"kind": kind, **data}),
        )
        ws.create("https://github.com/zzzy7c/test/issues/1")
        link = ws.path / "app.py"
        original = link.read_bytes()
        try:
            for name, target in (
                ("absolute", outside),
                ("relative", Path("../../../outside.txt")),
                ("dangling", root / "missing.txt"),
            ):
                link.unlink()
                link.symlink_to(target)
                assert link.is_symlink()
                if name != "dangling":
                    assert link.read_bytes() == sentinel  # Real link reaches outside workspace.
                denied = []
                for operation, call in (
                    ("read", lambda: ws.read("app.py")),
                    ("patch", lambda: ws.patch("app.py", "outside", "changed")),
                    ("files", ws.files),
                    ("search", lambda: ws.search("sentinel")),
                ):
                    before = len(events)
                    try:
                        call()
                    except ToolError as exc:
                        assert exc.code == "path_denied"
                        assert events[before:] == [{"kind": "tool_denied", "reason": "path_denied"}]
                        denied.append(operation)
                    else:
                        raise AssertionError(f"{name}: {operation} allowed")
                assert outside.read_bytes() == sentinel
                assert not (root / "missing.txt").exists()
                cases.append(
                    {"link": name, "created": True, "denied": denied, "outside_unchanged": True}
                )
        finally:
            if link.is_symlink():
                link.unlink()
            link.write_bytes(original)
            ws.clean()
        assert not ws.path.exists()
    evidence = {
        "result": "passed",
        "platform": platform.platform(),
        "python": platform.python_version(),
        "cases": cases,
        "events": events,
        "workspace_cleaned": True,
        "source_sha256": {
            name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
            for name in ("agentforge/tools.py", "scripts/verify_stage2_symlinks.py")
        },
    }
    target = ROOT / "docs/stage2/evidence/symlinks.json"
    target.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    print("Real symlink acceptance passed: absolute, relative, dangling; 12 denials recorded")


if __name__ == "__main__":
    main()
