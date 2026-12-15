
from datetime import timedelta


CACHE_TTL_METADATA_KEY = "cache_ttl"


def CacheTTL(ttl: int | timedelta):
    """
    Configure the cache TTL for a controller or route.

    Example:
        @Get("/")
        @UseInterceptors(CacheInterceptor)
        @CacheTTL(300)
        async def get_data(self):
            ...
    """
    if isinstance(ttl, bool):
        raise TypeError("Cache TTL must be a positive integer or timedelta.")

    if isinstance(ttl, int):
        if ttl <= 0:
            raise ValueError("Cache TTL must be greater than zero.")

    elif isinstance(ttl, timedelta):
        if ttl.total_seconds() <= 0:
            raise ValueError("Cache TTL must be greater than zero.")

    else:
        raise TypeError("Cache TTL must be a positive integer or timedelta.")

    def decorator(target):
        metadata = dict(
            getattr(target, "__pynest_metadata__", {})
        )

        metadata[CACHE_TTL_METADATA_KEY] = ttl

        setattr(
            target,
            "__pynest_metadata__",
            metadata,
        )

        return target

    return decorator
