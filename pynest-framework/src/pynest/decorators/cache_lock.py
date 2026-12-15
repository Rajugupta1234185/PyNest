
CACHE_LOCK_METADATA_KEY = "cache_lock"


def CacheLock(
    *,
    lock_timeout: int = 30,
    wait_timeout: float = 5.0,
    poll_interval: float = 0.1,
):
    """
    Enable Redis distributed locking for a cached GET route.

    lock_timeout: Redis lock lease in seconds.
    wait_timeout: Maximum time another request waits for the result.
    poll_interval: Time between cache checks.
    """
    if isinstance(lock_timeout, bool) or not isinstance(lock_timeout, int):
        raise TypeError("lock_timeout must be a positive integer.")

    if lock_timeout <= 0:
        raise ValueError("lock_timeout must be greater than zero.")

    for name, value in (
        ("wait_timeout", wait_timeout),
        ("poll_interval", poll_interval),
    ):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise TypeError(f"{name} must be a positive number.")

        if value <= 0:
            raise ValueError(f"{name} must be greater than zero.")

    def decorator(target):
        metadata = dict(
            getattr(target, "__pynest_metadata__", {})
        )

        metadata[CACHE_LOCK_METADATA_KEY] = {
            "lock_timeout": lock_timeout,
            "wait_timeout": float(wait_timeout),
            "poll_interval": float(poll_interval),
        }

        setattr(target, "__pynest_metadata__", metadata)
        return target

    return decorator
