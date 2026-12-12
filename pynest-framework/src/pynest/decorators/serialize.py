
def Serialize(dto: type):
    """
    Attach response serialization metadata to a controller
    or route handler.
    """

    if not isinstance(dto, type) and not (
        hasattr(dto, "__origin__")
    ):
        raise TypeError(
            "Serialize() expects a Pydantic model or a typed collection."
        )

    def decorator(target):
        setattr(
            target,
            "__pynest_serializer__",
            dto,
        )
        return target

    return decorator
