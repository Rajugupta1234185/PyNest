from dataclasses import dataclass
from typing import Callable


RateLimitKeyFunc = Callable[[object], str]


@dataclass(frozen=True)
class RateLimitOptions:
    limit: int = 100
    ttl: int = 60
    storage: str = "memory"
    strategy: str = "fixed"
    prefix: str = "pynest:ratelimit"
    redis_name: str = "default"
    key_func: RateLimitKeyFunc | None = None
    client_identifier: str = "ip"
    is_global: bool = False

    def __post_init__(self):
        if (
            isinstance(self.limit, bool)
            or not isinstance(self.limit, int)
            or self.limit <= 0
        ):
            raise ValueError("Rate limit must be a positive integer.")

        if (
            isinstance(self.ttl, bool)
            or not isinstance(self.ttl, int)
            or self.ttl <= 0
        ):
            raise ValueError("Rate limit TTL must be a positive integer.")

        if self.storage not in {"memory", "redis"}:
            raise ValueError("Storage must be either 'memory' or 'redis'.")

        if self.strategy not in {"fixed", "sliding"}:
            raise ValueError("Strategy must be either 'fixed' or 'sliding'.")

        if not isinstance(self.prefix, str) or not self.prefix.strip():
            raise ValueError("Rate limit prefix must be a non-empty string.")

        if not isinstance(self.redis_name, str) or not self.redis_name.strip():
            raise ValueError("Redis connection name must be non-empty.")

        if self.key_func is not None and not callable(self.key_func):
            raise ValueError("key_func must be callable.")

        if self.client_identifier not in {"ip", "connection", "user"}:
            raise ValueError(
                "client_identifier must be 'ip', 'connection', or 'user'."
            )
