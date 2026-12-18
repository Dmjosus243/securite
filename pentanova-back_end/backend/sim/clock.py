from datetime import UTC, datetime, timedelta
from time import monotonic

BASE_TIME = datetime(2026, 12, 18, tzinfo=UTC)


class SimClock:
    def __init__(self, speed: float):
        self.speed = speed
        self.reset()

    def reset(self, instant: datetime = BASE_TIME) -> None:
        self.instant = instant
        self.tick = monotonic()
        self.replaying = False

    def advance(self, instant: datetime) -> None:
        self.instant = instant
        self.replaying = True

    def resume(self) -> None:
        self.reset(self.instant)

    def now(self) -> datetime:
        if self.replaying:
            return self.instant
        return self.instant + timedelta(seconds=(monotonic() - self.tick) * self.speed)
