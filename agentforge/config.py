import math
import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    lease_seconds: float = 30
    poll_seconds: float = 1
    task_seconds: float = 900
    tool_image: str | None = None

    def __post_init__(self) -> None:
        if any(
            not math.isfinite(value) or value <= 0
            for value in (self.lease_seconds, self.poll_seconds, self.task_seconds)
        ):
            raise ValueError("Timing settings must be positive")

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            Path(os.environ.get("AGENTFORGE_DATA_DIR", ".agentforge")).resolve(),
            tool_image=os.environ.get("AGENTFORGE_TOOL_IMAGE"),
        )

    def prepare(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
