"""Trusted demo repository tools. No caller-supplied commands or credentials."""

import hashlib
import json
import os
import re
import subprocess
import time
import uuid
from collections.abc import Callable
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BASE = "470c13261a0a2474cda709645381a7779165083a"
ISSUES = {f"https://github.com/zzzy7c/test/issues/{i}" for i in (1, 2, 3)}


class ToolError(Exception):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def command(args: list[str], cwd: Path | None = None, timeout: float = 8) -> str:
    # Never invoke a shell; strip credential-bearing inherited environment.
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper()
        in {
            "PATH",
            "SYSTEMROOT",
            "WINDIR",
            "TEMP",
            "TMP",
            "PROGRAMDATA",
            "LOCALAPPDATA",
            "USERPROFILE",
            "DOCKER_HOST",
            "DOCKER_CONTEXT",
        }
    }
    result = subprocess.run(
        args,
        check=False,
        cwd=cwd,
        env=env,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    if result.returncode:
        raise ToolError("tool_error")
    return result.stdout + (result.stderr if args[:2] == ["docker", "logs"] else "")


class Workspace:
    def __init__(self, root: Path, run_id: str, event: Callable[..., None]):
        self.root = root.resolve()
        self.path = self.root / "worktrees" / str(uuid.UUID(run_id))
        self.repo = self.root / "managed.git"
        self.event = event

    def create(self, issue: str) -> None:
        if issue not in ISSUES:
            self.event("tool_denied", reason="repository_denied")
            raise ToolError("repository_denied")
        self.root.mkdir(parents=True, exist_ok=True)
        if not self.repo.exists():
            command(
                [
                    "git",
                    "clone",
                    "--bare",
                    str(ROOT / "docs/stage0/evidence/demo-baseline.bundle"),
                    str(self.repo),
                ]
            )
        command(["git", "--git-dir", str(self.repo), "config", "core.autocrlf", "false"])
        if command(["git", "--git-dir", str(self.repo), "rev-parse", "main"]).strip() != BASE:
            raise ToolError("baseline_mismatch")
        self.path.parent.mkdir(exist_ok=True)
        if self.path.exists():
            self.clean()
        command(
            [
                "git",
                "--git-dir",
                str(self.repo),
                "worktree",
                "add",
                "--detach",
                str(self.path),
                BASE,
            ]
        )
        self.event("workspace_created", base_sha=BASE)

    def checked(self, name: str, writable: bool = False) -> Path:
        parts = PurePosixPath(name).parts
        allowed = {"app.py"} if writable else {"app.py", "test_regression.py"}
        target = self.path / name
        if (
            not name
            or "\\" in name
            or PureWindowsPath(name).drive
            or PurePosixPath(name).is_absolute()
            or ".." in parts
            or name not in allowed
            or target.is_symlink()
            or target.resolve().parent != self.path.resolve()
        ):
            self.event("tool_denied", reason="path_denied")
            raise ToolError("path_denied")
        return target

    def files(self) -> list[str]:
        return [p for p in ("app.py", "test_regression.py") if self.checked(p).is_file()]

    def read(self, name: str) -> str:
        path = self.checked(name)
        if path.stat().st_size > 65536:
            raise ToolError("file_limit")
        return path.read_text(encoding="utf-8")

    def search(self, text: str) -> dict[str, list[str]]:
        return {
            name: [line for line in self.read(name).splitlines() if text in line][:100]
            for name in self.files()
        }

    def patch(self, name: str, before: str, after: str) -> None:
        path = self.checked(name, writable=True)
        source = self.read(name)
        if not before or source.count(before) != 1 or len(after.splitlines()) > 300:
            raise ToolError("patch_denied")
        updated = source.replace(before, after)
        if len(updated.encode()) > 65536:
            raise ToolError("file_limit")
        path.write_text(updated, encoding="utf-8", newline="\n")

    def diff(self) -> dict[str, str]:
        diff = command(
            [
                "git",
                "-c",
                "core.autocrlf=false",
                "diff",
                "--no-ext-diff",
                "--no-textconv",
                BASE,
                "--",
                "app.py",
            ],
            self.path,
        )
        return {"base_sha": BASE, "diff": diff, "sha256": hashlib.sha256(diff.encode()).hexdigest()}

    def clean(self) -> None:
        if self.path.exists():
            command(
                [
                    "git",
                    "--git-dir",
                    str(self.repo),
                    "worktree",
                    "remove",
                    "--force",
                    str(self.path),
                ]
            )
        self.event("workspace_cleaned", cleaned=not self.path.exists())


class ContainerRunner:
    def __init__(self, root: Path, image: str | None = None):
        if image is not None and not re.fullmatch(r"sha256:[a-f0-9]{64}", image):
            raise ValueError("An immutable local image ID is required")
        self.root, self.image = root, image
        self.journal = root / "active-container.json"

    def recover(self) -> None:
        if not self.journal.exists():
            return
        name = json.loads(self.journal.read_text())["name"]
        if not re.fullmatch(r"agentforge-[a-f0-9]{32}", name):
            raise ToolError("cleanup_unconfirmed")
        self.stop(name)

    def stop(self, name: str) -> None:
        # Both removal and confirmation share one bounded cleanup budget.
        deadline = time.monotonic() + 6

        def remaining() -> float:
            budget = deadline - time.monotonic()
            if budget <= 0:
                raise ToolError("cleanup_unconfirmed")
            return budget

        try:
            # rm --force kills the whole container cgroup, including descendants.
            command(["docker", "rm", "--force", name], timeout=min(3, remaining()))
        except (ToolError, subprocess.TimeoutExpired, OSError):
            pass
        try:
            names = command(["docker", "ps", "-a", "--format", "{{.Names}}"], timeout=remaining())
            if name in names.splitlines():
                raise ToolError("cleanup_unconfirmed")
        except (ToolError, subprocess.TimeoutExpired, OSError):
            raise ToolError("cleanup_unconfirmed") from None
        self.journal.unlink(missing_ok=True)

    def run(
        self, workspace: Workspace, tool: str, guard: Callable[[], None], timeout: float = 120
    ) -> dict[str, Any]:
        commands = {
            "regression": [
                "python",
                "-m",
                "pytest",
                "-q",
                "-p",
                "no:cacheprovider",
                "test_regression.py",
            ],
            "lint": ["python", "-m", "ruff", "check", "--no-cache", "app.py"],
        }
        if tool not in commands:
            workspace.event("tool_denied", reason="command_denied")
            raise ToolError("command_denied")
        return self._execute(workspace, commands[tool], guard, min(timeout, 120))

    def _execute(
        self, workspace: Workspace, argv: list[str], guard: Callable[[], None], timeout: float
    ) -> dict[str, Any]:
        """Private trusted verification seam; never exposed to model/API callers."""
        self.recover()
        if self.image is None:
            raise ToolError("tool_error")
        guard()
        name = "agentforge-" + uuid.uuid4().hex
        self.root.mkdir(parents=True, exist_ok=True)
        self.journal.write_text(json.dumps({"name": name}))  # Before create, survives host crash.
        started = time.monotonic()
        reason = "completed"
        output: dict[str, Any] = {}
        deadline = started + timeout

        def checked_command(args: list[str]) -> str:
            guard()
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ToolError("tool_timeout")
            try:
                result = command(args, timeout=min(2, remaining))
            except subprocess.TimeoutExpired:
                guard()
                if time.monotonic() >= deadline:
                    raise ToolError("tool_timeout") from None
                raise ToolError("tool_error") from None
            guard()  # In particular, cancellation during create must prevent start.
            return result

        try:
            checked_command(
                [
                    "docker",
                    "create",
                    "--name",
                    name,
                    "--init",
                    "--network",
                    "none",
                    "--user",
                    "65534:65534",
                    "--read-only",
                    "--cap-drop",
                    "ALL",
                    "--security-opt",
                    "no-new-privileges",
                    "--cpus",
                    "1",
                    "--memory",
                    "256m",
                    "--memory-swap",
                    "256m",
                    "--pids-limit",
                    "64",
                    "--log-opt",
                    "max-size=1m",
                    "--tmpfs",
                    "/tmp:rw,noexec,nosuid,size=32m",
                    "--mount",
                    f"type=bind,source={workspace.path},target=/workspace,readonly",
                    self.image,
                    *argv,
                ]
            )
            checked_command(["docker", "start", name])
            while True:
                guard()
                state = json.loads(checked_command(["docker", "inspect", name]))[0]["State"]
                if not state["Running"]:
                    output = {
                        "exit_code": state["ExitCode"],
                        "log": checked_command(["docker", "logs", "--tail", "200", name])[-65536:],
                    }
                    break
                if time.monotonic() - started >= timeout:
                    raise ToolError("tool_timeout")
                time.sleep(0.1)
        except BaseException as exc:
            reason = getattr(exc, "code", "tool_error")
            raise
        finally:
            stopping = time.monotonic()
            self.stop(name)
            workspace.event(
                "tool_stopped",
                reason=reason,
                stop_seconds=time.monotonic() - stopping,
                elapsed=time.monotonic() - started,
                cleaned=True,
                **output,
            )
        return output


class Runtime:
    def __init__(self, root: Path, image: str):
        self.root = root
        self.runner = ContainerRunner(root, image)

    def prepare(self, store: Any, run_id: str, owner: str) -> Workspace:
        def event(kind: str, **data: Any) -> None:
            with store.transaction() as db:
                # Stop evidence must survive cancellation; owner/lease still fenced.
                row = store._row(db, run_id)
                if row["owner"] != owner or row["lease_until"] <= time.time():
                    raise ToolError("lease_lost")
                store._event(db, run_id, kind, **data)

        def guard() -> None:
            with store.transaction(timeout=0.5) as db:
                store.guard(db, run_id, owner)

        workspace = Workspace(self.root, run_id, event)
        try:
            workspace.create(store.get(run_id).issue_url)
            result = self.runner.run(workspace, "regression", guard)
            event("baseline_result", **result, base_sha=BASE)
            if result["exit_code"] != 0:
                raise ToolError("baseline_failed")
        except BaseException:
            if not self.runner.journal.exists():
                workspace.clean()
            raise
        return workspace
