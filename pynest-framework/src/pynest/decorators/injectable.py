def Injectable(scope: str = "singleton"):
    allowed_scopes = {"singleton", "transient", "request"}

    if scope not in allowed_scopes:
        raise ValueError(f"Invalid scope: {scope}")

    def decorator(cls):
        cls.__pynest_scope__ = scope
        return cls

    return decorator