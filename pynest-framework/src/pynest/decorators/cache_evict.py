
CACHE_EVICT_METADATA_KEY = "cache_evict"


def CacheEvict(*namespaces: str):
    """
    Invalidate one or more cache namespaces after a successful handler.

    Example:
        @CacheEvict("users", "user-profile")
    """
    if not namespaces:
        raise ValueError("At least one cache namespace is required.")

    normalized = []

    for namespace in namespaces:
        if not isinstance(namespace, str) or not namespace.strip():
            raise ValueError(
                "Cache namespaces must be non-empty strings."
            )

        namespace = namespace.strip()

        if "*" in namespace:
            raise ValueError(
                "Cache namespaces cannot contain wildcards."
            )

        normalized.append(namespace)

    def decorator(target):
        metadata = dict(
            getattr(target, "__pynest_metadata__", {})
        )

        existing = tuple(
            metadata.get(CACHE_EVICT_METADATA_KEY, ())
        )

        metadata[CACHE_EVICT_METADATA_KEY] = tuple(
            dict.fromkeys((*existing, *normalized))
        )

        setattr(target, "__pynest_metadata__", metadata)
        return target

    return decorator
