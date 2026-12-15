
CACHE_PUT_METADATA_KEY = "cache_put"


def CachePut():
    """
    Force a GET handler to execute and refresh its cached response.

    Must be used with CacheTTL and CacheInterceptor.
    """
    def decorator(target):
        metadata = dict(
            getattr(target, "__pynest_metadata__", {})
        )

        metadata[CACHE_PUT_METADATA_KEY] = True

        setattr(target, "__pynest_metadata__", metadata)
        return target

    return decorator
