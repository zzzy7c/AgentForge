"""Trusted, journaled GitHub publisher. Credentials never enter Git or tools."""

import hashlib
import os
import time
from pathlib import Path
from typing import Any

import httpx

from agentforge.store import Conflict, Store
from agentforge.tools import BASE, ISSUES, ContainerRunner, Workspace, command
from agentforge.worker import execution_lock


class PublishError(Exception):
    pass


class GitHub:
    def __init__(self, token: str):
        if not token:
            raise Conflict("GH_TOKEN required in API process")
        self.client = httpx.Client(
            base_url="https://api.github.com/repos/zzzy7c/test/",
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            },
            timeout=15,
            follow_redirects=False,
            trust_env=False,
        )

    def request(self, method: str, path: str, **kwargs: Any) -> Any:
        try:
            response = self.client.request(method, path, **kwargs)
        except httpx.HTTPError:
            raise PublishError("publication_uncertain") from None
        if response.status_code == 404 and method == "GET":
            return None
        if response.status_code not in {200, 201}:
            code = (
                "publication_auth" if response.status_code in {401, 403} else "publication_remote"
            )
            raise PublishError(code)
        return response.json()


def publish(
    store: Store, root: Path, run_id: str, digest: str, github: Any = None
) -> dict[str, Any]:
    root.mkdir(parents=True, exist_ok=True)
    with execution_lock(root / "worker.lock") as acquired:
        if not acquired:
            raise Conflict("Worker or publisher is active")
        # The OS lock does not prove an orphaned execution unit has stopped.
        if (root / "active-model.json").exists():
            store.mark_model_cleanup_unconfirmed()
            raise Conflict("cleanup_unconfirmed")
        try:
            ContainerRunner(root / "tools").recover()
        except Exception:  # noqa: BLE001 -- unknown cleanup outcomes must fail closed
            raise Conflict("cleanup_unconfirmed") from None
        with store.transaction() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS publications (
                run_id TEXT PRIMARY KEY, digest TEXT NOT NULL, branch TEXT NOT NULL,
                commit_sha TEXT, pr_url TEXT)""")
            run = store._row(db, run_id)
            review = store._review(db, run_id)
            approval = review["approval"]
            if (
                digest != review["digest"]
                or not approval
                or not approval["approved"]
                or run["cancel_requested"]
                or run["issue_url"] not in ISSUES
            ):
                raise Conflict("Current explicit approval required")
            existing = db.execute("SELECT * FROM publications WHERE run_id=?", (run_id,)).fetchone()
            if existing and existing["digest"] != digest:
                raise Conflict("Publication digest changed")
            if existing and existing["pr_url"]:
                return {**dict(existing), "id": run_id}
            if run["status"] not in {"awaiting_approval", "publishing", "needs_attention"}:
                raise Conflict("Task cannot publish")
            items = {a["node"]: a["content"] for a in review["artifacts"]}
            if set(items) != {"planner", "coder", "tester", "reviewer"} or any(
                a.get("simulated", True) or a.get("base_sha") != BASE for a in items.values()
            ):
                raise Conflict("Real verified artifacts required")
            patch = items["coder"]["result"]
            checks = items["tester"]["result"]
            if (
                set(checks) != {"regression", "lint", "acceptance"}
                or any(c["exit_code"] != 0 for c in checks.values())
                or not items["reviewer"]["result"]["approved"]
                or patch["base_sha"] != BASE
                or not patch["diff"]
                or hashlib.sha256(patch["diff"].encode()).hexdigest() != patch["sha256"]
            ):
                raise Conflict("Verification failed")
            branch = "agentforge/" + run_id + "-" + digest[:12]
            issue = run["issue_url"]
            api = github or GitHub(os.environ.get("GH_TOKEN", ""))
            db.execute(
                "INSERT OR IGNORE INTO publications VALUES(?,?,?,NULL,NULL)",
                (run_id, digest, branch),
            )
            db.execute(
                "UPDATE runs SET status='publishing',error=NULL,updated_at=? WHERE id=?",
                (time.time(), run_id),
            )
        workspace = Workspace(root / "publication", run_id, lambda *a, **k: None)
        try:
            if api.request("GET", "git/ref/heads/main")["object"]["sha"] != BASE:
                raise PublishError("publication_base_moved")
            if (
                not patch["diff"].startswith("diff --git a/app.py b/app.py\n")
                or patch["diff"].count("diff --git ") != 1
                or any(
                    line.startswith(
                        (
                            "new file mode",
                            "deleted file mode",
                            "old mode",
                            "new mode",
                            "rename ",
                            "copy ",
                            "GIT binary",
                        )
                    )
                    for line in patch["diff"].splitlines()
                )
            ):
                raise PublishError("publication_patch_mismatch")
            workspace.create(issue)
            patch_file = workspace.path / "approved.patch"
            patch_file.write_text(patch["diff"], encoding="utf-8", newline="\n")
            command(["git", "apply", "--check", str(patch_file)], workspace.path)
            command(["git", "apply", str(patch_file)], workspace.path)
            if workspace.diff() != patch:
                raise PublishError("publication_patch_mismatch")
            with store.transaction() as db:
                record = dict(
                    db.execute("SELECT * FROM publications WHERE run_id=?", (run_id,)).fetchone()
                )
            sha = record["commit_sha"]
            if not sha:
                base = api.request("GET", "git/commits/" + BASE)
                tree = api.request(
                    "POST",
                    "git/trees",
                    json={
                        "base_tree": base["tree"]["sha"],
                        "tree": [
                            {
                                "path": "app.py",
                                "mode": "100644",
                                "type": "blob",
                                "content": workspace.read("app.py"),
                            }
                        ],
                    },
                )
                commit = api.request(
                    "POST",
                    "git/commits",
                    json={
                        "message": f"fix: resolve {issue}\n\nApproval: {digest}",
                        "tree": tree["sha"],
                        "parents": [BASE],
                        "author": {
                            "name": "AgentForge",
                            "email": "agentforge@localhost",
                            "date": "2026-11-29T00:00:00Z",
                        },
                    },
                )
                sha = commit["sha"]
                with store.transaction() as db:
                    db.execute("UPDATE publications SET commit_sha=? WHERE run_id=?", (sha, run_id))
            ref = api.request("GET", "git/ref/heads/" + branch)
            if ref is None:
                api.request("POST", "git/refs", json={"ref": "refs/heads/" + branch, "sha": sha})
            elif ref["object"]["sha"] != sha:
                raise PublishError("publication_branch_conflict")
            if api.request("GET", "git/ref/heads/main")["object"]["sha"] != BASE:
                raise PublishError("publication_base_moved")
            prs = api.request(
                "GET",
                "pulls",
                params={
                    "state": "all",
                    "head": "zzzy7c:" + branch,
                    "base": "main",
                    "per_page": 100,
                },
            )
            if len(prs) > 1:
                raise PublishError("publication_pr_conflict")
            pr = (
                prs[0]
                if prs
                else api.request(
                    "POST",
                    "pulls",
                    json={
                        "title": "AgentForge: resolve issue " + issue.rsplit("/", 1)[1],
                        "head": branch,
                        "base": "main",
                        "draft": True,
                        "body": f"Closes {issue}\n\nFrozen demo repair; only app.py changed.\n\nBase: {BASE}\nApproval: {digest}\nDiff SHA256: {patch['sha256']}\n\nTests: regression, lint, independent acceptance: exit 0.\n\nKnown limits: frozen Windows demo workflow; no arbitrary repository support.\nRun: {run_id}",
                    },
                )
            )
            if (
                not pr["draft"]
                or pr["state"] != "open"
                or pr["head"]["sha"] != sha
                or pr["base"]["ref"] != "main"
            ):
                raise PublishError("publication_pr_conflict")
            with store.transaction() as db:
                db.execute(
                    "UPDATE publications SET pr_url=? WHERE run_id=?", (pr["html_url"], run_id)
                )
                db.execute(
                    "UPDATE runs SET status='completed',updated_at=? WHERE id=?",
                    (time.time(), run_id),
                )
                store._event(
                    db,
                    run_id,
                    "published",
                    branch=branch,
                    commit_sha=sha,
                    pr_url=pr["html_url"],
                    digest=digest,
                )
            return {
                "id": run_id,
                "commit_sha": sha,
                "branch": branch,
                "pr_url": pr["html_url"],
                "digest": digest,
            }
        except Exception as exc:  # noqa: BLE001 -- fence uncertain external effects
            code = str(exc) if isinstance(exc, PublishError) else "publication_uncertain"
            with store.transaction() as db:
                db.execute(
                    "UPDATE runs SET status='needs_attention',error=?,updated_at=? WHERE id=?",
                    (code, time.time(), run_id),
                )
                store._event(db, run_id, "publication_paused", reason=code)
            raise Conflict(code) from None
        finally:
            workspace.clean()
            if github is None:
                api.client.close()
