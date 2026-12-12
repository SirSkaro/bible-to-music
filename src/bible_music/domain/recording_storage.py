from dataclasses import dataclass

from .scripture import PassagePlanRevision


@dataclass(frozen=True)
class RecordingLimit:
    bytes: int | None

    def __post_init__(self) -> None:
        if self.bytes is not None and self.bytes < 0:
            raise ValueError("Recording limit must be zero or greater.")


@dataclass(frozen=True)
class WorkspaceRecordingStorage:
    limit: RecordingLimit
    used_bytes: int
    passage_plan_bytes: tuple[tuple[PassagePlanRevision, int], ...]

    @property
    def admits_new_take(self) -> bool:
        limit = self.limit.bytes
        return limit is None or self.used_bytes < limit

    @property
    def remaining_bytes(self) -> int | None:
        limit = self.limit.bytes
        return None if limit is None else max(0, limit - self.used_bytes)

    @property
    def overage_bytes(self) -> int:
        limit = self.limit.bytes
        return 0 if limit is None else max(0, self.used_bytes - limit)
