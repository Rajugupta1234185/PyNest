def UseMiddleware(*middlewares: type):
    def decorator(target):
        existing = getattr(
            target,
            "__pynest_middlewares__",
            (),
        )

        setattr(
            target,
            "__pynest_middlewares__",
            (*existing, *middlewares),
        )

        return target

    return decorator