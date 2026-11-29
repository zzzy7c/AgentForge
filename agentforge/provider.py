from typing import Any, Protocol


class Provider(Protocol):
    def execute(self, node: str, issue_url: str) -> dict[str, Any]: ...


class FakeProvider:
    """Deterministic simulation: no network, credentials, repository edits or tests."""

    def execute(self, node: str, issue_url: str) -> dict[str, Any]:
        return {
            "node": node,
            "issue_url": issue_url,
            "simulated": True,
            "summary": f"Offline {node} completed",
            "usage": None,
            "verification": "simulated; no tests executed",
        }
