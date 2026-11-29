from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class Status(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    AWAITING_APPROVAL = "awaiting_approval"
    PUBLISHING = "publishing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    NEEDS_ATTENTION = "needs_attention"


class SubmitRun(BaseModel):
    model_config = ConfigDict(extra="forbid")
    issue_url: str = Field(
        pattern=r"^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/issues/[1-9][0-9]*$",
        max_length=500,
    )


class Run(BaseModel):
    id: str
    issue_url: str
    status: Status
    node: str | None
    cancel_requested: bool
    created_at: float
    updated_at: float
    lease_until: float | None
    error: str | None
    provider: str = "fake"


class Event(BaseModel):
    run_id: str
    seq: int
    kind: str
    node: str | None
    created_at: float
    data: dict[str, Any]


class Artifact(BaseModel):
    run_id: str
    node: str
    kind: str
    content: dict[str, Any]
    sha256: str
    created_at: float
