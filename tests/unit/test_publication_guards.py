import os
import subprocess
import sys
from pathlib import Path

import httpx
import pytest

from scripts.publish_stage0 import list_issues, verify_checkout

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("script", ["publish_stage0.py", "verify_stage0.py"])
def test_optimized_mode_cannot_bypass_checks(script: str) -> None:
    result = subprocess.run(
        [sys.executable, "-O", str(ROOT / "scripts" / script)],
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert result.returncode != 0
    if script == "publish_stage0.py":
        assert '"error_type": "RuntimeError"' in result.stdout
    else:
        assert "unsupported" in result.stderr


def test_wrong_bundle_revision_rejected(tmp_path: Path) -> None:
    subprocess.run(
        [
            "git",
            "clone",
            "--branch",
            "main",
            str(ROOT / "docs/stage0/evidence/demo-baseline.bundle"),
            str(tmp_path / "demo"),
        ],
        check=True,
        capture_output=True,
        timeout=30,
    )
    checkout = tmp_path / "demo"
    verify_checkout(checkout, os.environ.copy())
    subprocess.run(
        [
            "git",
            "-C",
            str(checkout),
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.invalid",
            "-c",
            "commit.gpgsign=false",
            "commit",
            "--allow-empty",
            "-m",
            "test: 验证拒绝错误基线",
        ],
        check=True,
        capture_output=True,
        timeout=30,
    )
    with pytest.raises(ValueError, match="revision"):
        verify_checkout(checkout, os.environ.copy())


def test_issue_marker_on_second_page_is_not_missed() -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        if request.url.params["page"] == "1":
            return httpx.Response(200, json=[{"pull_request": {}}] * 100)
        return httpx.Response(200, json=[{"body": "existing stage0 issue"}])

    with httpx.Client(base_url="https://fake", transport=httpx.MockTransport(respond)) as c:
        assert list_issues(c) == [{"body": "existing stage0 issue"}]
