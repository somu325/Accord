import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Protocol


class Clock(Protocol):
    def now(self) -> datetime: ...


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)


class AnchoredClock:
    """Starts at a timezone-aware UTC anchor and advances with monotonic elapsed time."""

    def __init__(self, anchor: datetime) -> None:
        if anchor.utcoffset() is None:
            raise ValueError("AnchoredClock requires a timezone-aware datetime")
        self._anchor = anchor.astimezone(UTC)
        self._started = time.monotonic()

    def now(self) -> datetime:
        elapsed = time.monotonic() - self._started
        return self._anchor + timedelta(seconds=elapsed)


@dataclass(frozen=True)
class FrozenClock:
    instant: datetime = datetime(2026, 12, 7, 4, 30, tzinfo=UTC)

    def __post_init__(self) -> None:
        if self.instant.utcoffset() is None:
            raise ValueError("FrozenClock requires a timezone-aware datetime")

    def now(self) -> datetime:
        return self.instant.astimezone(UTC)
