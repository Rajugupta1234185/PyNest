
CACHE_KEY_METADATA_KEY = "cache_key"


def CacheKey(namespace: str):
    """
    Assign a cache namespace to a controller or route.

    All query/authentication variants use the same namespace,
    allowing them to be invalidated together.
    """
    if not isinstance(namespace, str) or not namespace.strip():
        raise ValueError("Cache namespace must be a non-empty string.")

    namespace = namespace.strip()

    if "*" in namespace:
        raise ValueError("Cache namespace cannot contain wildcards.")

    def decorator(target):
        metadata = dict(
            getattr(target, "__pynest_metadata__", {})
        )
        metadata[CACHE_KEY_METADATA_KEY] = namespace
        setattr(target, "__pynest_metadata__", metadata)
        return target

    return decorator
