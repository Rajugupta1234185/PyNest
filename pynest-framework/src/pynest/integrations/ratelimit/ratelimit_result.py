from dataclasses import dataclass


@dataclass(frozen=True)
class RateLimitResult:
    allowed: bool
    limit: int
    current: int
    remaining: int
    retry_after: float

    @property
    def reset_after(self) -> int:
        return max(0, int(self.retry_after + 0.999999))