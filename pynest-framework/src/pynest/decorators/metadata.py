
def SetMetadata(key: str, value):
    def decorator(target):
        metadata = dict(
            getattr(target, "__pynest_metadata__", {})
        )

        metadata[key] = value

        target.__pynest_metadata__ = metadata

        return target

    return decorator
