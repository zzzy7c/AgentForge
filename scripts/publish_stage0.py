"""Publish only the user-authorized frozen demo and three Issues; never create a PR."""

import base64
import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]
REPO = "zzzy7c/test"
BASE = "470c13261a0a2474cda709645381a7779165083a"


def verify_checkout(checkout: Path, env: dict[str, str]) -> None:
    result = subprocess.run(
        ["git", "-C", str(checkout), "rev-parse", "HEAD"],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if result.returncode or result.stdout.strip() != BASE:
        raise ValueError("Bundle revision differs from frozen baseline")


def list_issues(client: httpx.Client) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    for page in range(1, 101):
        response = client.get(
            f"/repos/{REPO}/issues",
            params={"state": "all", "per_page": 100, "page": page},
        )
        response.raise_for_status()
        batch = response.json()
        issues.extend(i for i in batch if "pull_request" not in i)
        if len(batch) < 100:
            return issues
    raise ValueError("Issue listing exceeded probe limit; refusing incomplete deduplication")


def main() -> None:
    if not __debug__:
        raise RuntimeError("Optimized Python mode is unsupported for this verification script")
    token = os.environ["GH_TOKEN"]
    evidence = ROOT / "docs/stage0/evidence"
    tasks = json.loads((evidence / "tasks.json").read_text(encoding="utf-8"))
    if {t["id"] for t in tasks} != {"greet", "square", "items"} or len(tasks) != 3:
        raise ValueError("Unexpected task set")
    if any(t["base_sha"] != BASE for t in tasks):
        raise ValueError("Task baseline differs from authorized baseline")
    with httpx.Client(
        base_url="https://api.github.com",
        headers={"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json"},
        timeout=30,
    ) as client:
        response = client.get(f"/repos/{REPO}")
        response.raise_for_status()
        repo = response.json()
        assert repo["owner"]["login"] == "zzzy7c"
        assert repo["permissions"]["push"] and repo["has_issues"]
        assert repo["default_branch"] == "main"
        branches = client.get(f"/repos/{REPO}/branches", params={"per_page": 100})
        branches.raise_for_status()
        existing = branches.json()
        assert not existing or (
            len(existing) == 1
            and existing[0]["name"] == "main"
            and existing[0]["commit"]["sha"] == BASE
        ), "Existing branch differs from frozen baseline; refusing to overwrite"
        git_env = os.environ.copy()
        git_env.update(
            {
                "GIT_CONFIG_COUNT": "2",
                "GIT_CONFIG_KEY_0": "http.https://github.com/.extraheader",
                "GIT_CONFIG_VALUE_0": "Authorization: Basic "
                + base64.b64encode(("x-access-token:" + token).encode()).decode(),
                "GIT_CONFIG_KEY_1": "credential.helper",
                "GIT_CONFIG_VALUE_1": "",
                "GIT_TERMINAL_PROMPT": "0",
            }
        )
        with tempfile.TemporaryDirectory(prefix="agentforge-publish-") as temp:
            checkout = Path(temp) / "demo"
            for cmd in (
                [
                    "git",
                    "clone",
                    "--branch",
                    "main",
                    str(evidence / "demo-baseline.bundle"),
                    str(checkout),
                ],
                [
                    "git",
                    "-C",
                    str(checkout),
                    "push",
                    f"https://github.com/{REPO}.git",
                    "main:refs/heads/main",
                ],
            ):
                if "push" in cmd:
                    verify_checkout(checkout, git_env)
                result = subprocess.run(
                    cmd,
                    env=git_env,
                    capture_output=True,
                    timeout=120,
                    check=False,
                )
                if result.returncode:
                    raise RuntimeError("Git operation failed; raw output withheld")
        remote = client.get(f"/repos/{REPO}/git/ref/heads/main")
        remote.raise_for_status()
        assert remote.json()["object"]["sha"] == BASE
        existing_issues = list_issues(client)
        for task in tasks:
            task_id = task["id"]
            marker = f"<!-- agentforge-stage0:{task_id}:{BASE} -->"
            matches = [i for i in existing_issues if marker in (i.get("body") or "")]
            assert len(matches) <= 1, "Duplicate Issue markers"
            if matches:
                issue = matches[0]
            else:
                text = (ROOT / task["issue_input"]).read_text(encoding="utf-8")
                lines = text.splitlines()
                body = "\n".join(lines[1:]).replace(
                    "离线 Issue 输入（尚未创建 GitHub Issue）", "Issue 输入"
                )
                body += (
                    f"\n\n固定 base SHA：`{BASE}`\n目标分支：`main`\n"
                    "允许修改：仅 `app.py`，最多300行 Diff；禁止改测试/验证配置。\n"
                    "平台持有独立验收测试，执行回归与独立断言；验收命令和测试摘要见 "
                    "AgentForge 的 docs/stage0/evidence/tasks.json。\n\n" + marker
                )
                created = client.post(
                    f"/repos/{REPO}/issues",
                    json={
                        "title": "[AgentForge stage0] " + lines[0].lstrip("# "),
                        "body": body,
                    },
                )
                created.raise_for_status()
                issue = created.json()
            task.update(
                {"issue_url": issue["html_url"], "repository": REPO, "target_branch": "main"}
            )
            # Persist after each side effect, enabling recovery by marker on rerun.
            (evidence / "tasks.json").write_text(json.dumps(tasks, indent=2), encoding="utf-8")
        record = {
            "repository": REPO,
            "http_status": 200,
            "default_branch": "main",
            "base_sha": BASE,
            "read_verified": True,
            "write_verified": True,
            "push": "passed",
            "remote_sha_verified": True,
            "issues": [t["issue_url"] for t in tasks],
            "draft_pr_created": False,
        }
        (evidence / "github.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
        print(json.dumps(record))


if __name__ == "__main__":
    try:
        main()
    except (
        httpx.HTTPError,
        OSError,
        ValueError,
        KeyError,
        AssertionError,
        RuntimeError,
        subprocess.TimeoutExpired,
    ) as error:
        # Do not expose credential-bearing requests, URLs or subprocess output.
        print(json.dumps({"status": "failed", "error_type": type(error).__name__}))
        raise SystemExit(1) from None
