"""Freeze a reproducible local demo Git baseline and verify each reference repair."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(args: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=120, check=False)


def main() -> None:
    if not __debug__:
        raise RuntimeError("Optimized Python mode is unsupported for this verification script")
    evidence = ROOT / "docs" / "stage0" / "evidence"
    evidence.mkdir(parents=True, exist_ok=True)
    manifest = evidence / "tasks.json"
    previous = (
        {task["id"]: task for task in json.loads(manifest.read_text(encoding="utf-8"))}
        if manifest.exists()
        else {}
    )
    source = (ROOT / "fixtures/demo/app.py").read_text(encoding="utf-8")
    changes = {
        "greet": ("{name}!", "{name.strip()}!"),
        "square": ("value + value", "value * value"),
        "items": ("from fastapi import FastAPI", "from fastapi import FastAPI, Query"),
    }
    results = []
    with tempfile.TemporaryDirectory(prefix="agentforge-stage0-") as temp:
        repo = Path(temp)
        for name in ("app.py", "test_regression.py"):
            shutil.copyfile(ROOT / "fixtures/demo" / name, repo / name)
        env = os.environ.copy()
        env.update(
            {
                "GIT_AUTHOR_DATE": "2026-11-28T00:00:00Z",
                "GIT_COMMITTER_DATE": "2026-11-28T00:00:00Z",
            }
        )
        commands = [
            ["git", "init", "--initial-branch=main", "."],
            ["git", "config", "core.autocrlf", "false"],
            ["git", "add", "app.py", "test_regression.py"],
            [
                "git",
                "-c",
                "user.name=AgentForge Fixture",
                "-c",
                "user.email=fixture@agentforge.invalid",
                "-c",
                "commit.gpgsign=false",
                "commit",
                "-m",
                "test: 冻结演示基线",
            ],
        ]
        for cmd in commands:
            subprocess.run(cmd, cwd=repo, env=env, check=True, capture_output=True)
        sha = run(["git", "rev-parse", "HEAD"], repo).stdout.strip()
        bundle = evidence / "demo-baseline.bundle"
        if bundle.exists():
            bundle.unlink()
        subprocess.run(
            ["git", "bundle", "create", str(bundle), "main"],
            cwd=repo,
            check=True,
            capture_output=True,
        )
        regression = run([sys.executable, "-m", "pytest", "-q", "test_regression.py"], repo)
        (evidence / "baseline.txt").write_text(regression.stdout + regression.stderr)
        assert regression.returncode == 0
        for task, (old, new) in changes.items():
            (repo / "app.py").write_text(source, encoding="utf-8", newline="\n")
            test = ROOT / "tests/acceptance" / f"test_{task}.py"
            # Copy independent tests into the temporary runner, never into the frozen repo.
            target = repo / "test_acceptance.py"
            shutil.copyfile(test, target)
            cmd = [
                sys.executable,
                "-m",
                "pytest",
                "-q",
                "test_regression.py",
                "test_acceptance.py",
                "--import-mode=importlib",
            ]
            before = run(cmd, repo)
            assert before.returncode == 1, before.stdout + before.stderr
            fixed = source.replace(old, new)
            if task == "items":
                fixed = fixed.replace("limit: int = 10", "limit: int = Query(10, ge=1, le=100)")
            (repo / "app.py").write_text(fixed, encoding="utf-8", newline="\n")
            # Avoid bytecode timestamp/size caching between candidate revisions.
            shutil.rmtree(repo / "__pycache__", ignore_errors=True)
            after = run(cmd, repo)
            assert after.returncode == 0, after.stdout + after.stderr
            diff = run(["git", "diff", "--", "app.py"], repo)
            (evidence / f"{task}.patch").write_text(diff.stdout, encoding="utf-8")
            (evidence / f"{task}.txt").write_text(
                f"COMMAND: {' '.join(cmd[1:])}\nBEFORE (exit={before.returncode})\n"
                + before.stdout
                + before.stderr
                + f"\nAFTER (exit={after.returncode})\n"
                + after.stdout
                + after.stderr,
                encoding="utf-8",
            )
            results.append(
                {
                    "id": task,
                    "base_sha": sha,
                    "issue_input": f"docs/stage0/tasks/{task}.md",
                    "issue_url": previous.get(task, {}).get("issue_url")
                    if previous.get(task, {}).get("base_sha") == sha
                    else None,
                    "allowed_files": ["app.py"],
                    "acceptance_test": str(test.relative_to(ROOT)),
                    "acceptance_sha256": hashlib.sha256(test.read_bytes()).hexdigest(),
                    "before_exit": before.returncode,
                    "after_exit": after.returncode,
                }
            )
            if results[-1]["issue_url"]:
                results[-1].update(
                    {
                        "repository": previous[task]["repository"],
                        "target_branch": previous[task]["target_branch"],
                    }
                )
    (evidence / "tasks.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps({"baseline": sha, "tasks": 3, "status": "offline_passed"}))


if __name__ == "__main__":
    main()
