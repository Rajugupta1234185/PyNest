from dataclasses import dataclass


@dataclass(frozen=True)
class CacheOptions:
    redis_name: str = "default"
    prefix: str = "pynest:cache"
    is_global: bool = False