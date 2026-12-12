def UsePipes(*pipes: type):
    def decorator(target):
        existing = getattr(target, "__pynest_pipes__", ())

        setattr(
            target,
            "__pynest_pipes__",
            (*existing, *pipes),
        )

        return target

    return decorator