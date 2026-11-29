"""Reproducible stage1 checks with Python socket egress denied after installation."""

import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    if not __debug__:
        raise RuntimeError("Do not run acceptance with Python optimization")
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence", type=Path, default=ROOT / "docs/stage1/evidence")
    args = parser.parse_args()
    target = args.evidence.resolve()
    target.mkdir(parents=True, exist_ok=True)
    # Explicit allowlist: inherited provider credentials and tracing configuration
    # never reach test/API/Worker processes. Do not dump environment values.
    keep = {
        "PATH",
        "SYSTEMROOT",
        "WINDIR",
        "TEMP",
        "TMP",
        "COMSPEC",
        "PATHEXT",
        "SYSTEMDRIVE",
        "NUMBER_OF_PROCESSORS",
        "PROCESSOR_ARCHITECTURE",
    }
    env = {key: value for key, value in os.environ.items() if key.upper() in keep}
    env["PYTHONPATH"] = os.pathsep.join([str(ROOT / "tests/offline"), str(ROOT)])
    env["PYTHONNOUSERSITE"] = "1"
    env["STAGE1_EVIDENCE_DIR"] = str(target)
    env["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
    probe = """import socket
try:
    socket.create_connection(('198.51.100.1', 443), timeout=1)
except PermissionError:
    print('non-loopback socket denied by audit policy')
else:
    raise RuntimeError('egress guard was not enforced')
"""
    commands = [
        ["-c", probe],
        ["-m", "pip", "check"],
        ["-m", "pip", "freeze"],
        ["-m", "pytest", "-q"],
        ["-m", "ruff", "check", "."],
        ["-m", "ruff", "format", "--check", "."],
        [
            "-m",
            "mypy",
            "agentforge",
            "scripts",
            "fixtures/demo/app.py",
            "tests/unit",
            "tests/offline",
        ],
        ["-m", "compileall", "-q", "agentforge", "scripts"],
    ]
    checks = []
    for index, command in enumerate(commands):
        started = time.time()
        result = subprocess.run(
            [sys.executable, *command],
            cwd=ROOT,
            env=env,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=240,
        )
        output = result.stdout + result.stderr
        (target / f"check-{index}.txt").write_text(output, encoding="utf-8")
        checks.append(
            {
                "command": command,
                "exit_code": result.returncode,
                "started_at": started,
                "seconds": time.time() - started,
                "output": f"check-{index}.txt",
            }
        )
        print(f"{index}: exit={result.returncode} {command[:3]}", flush=True)
    report = {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "prefix": sys.prefix,
        "base_prefix": sys.base_prefix,
        "isolated_venv": sys.prefix != sys.base_prefix,
        "system_site_packages_disabled": "include-system-site-packages = false"
        in (Path(sys.prefix) / "pyvenv.cfg").read_text().lower(),
        "lock_sha256": hashlib.sha256((ROOT / "requirements-stage1.lock").read_bytes()).hexdigest(),
        "network_policy": "Python audit hooks deny non-loopback socket/DNS operations; native processes are not sandboxed",
        "credential_policy": "Child environment allowlist; no model/GitHub credentials",
        "source_sha256": {
            str(path.relative_to(ROOT)).replace("\\", "/"): hashlib.sha256(
                path.read_bytes()
            ).hexdigest()
            for folder in ("agentforge", "scripts", "tests")
            for path in sorted((ROOT / folder).rglob("*.py"))
            if "__pycache__" not in path.parts
        },
        "checks": checks,
    }
    (target / "summary.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return int(any(check["exit_code"] != 0 for check in checks))


if __name__ == "__main__":
    raise SystemExit(main())
