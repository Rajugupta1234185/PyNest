def UseInterceptors(*interceptors: type):

    def decorator(target):

        existing = getattr(
            target,
            "__pynest_interceptors__",
            (),
        )

        setattr(
            target,
            "__pynest_interceptors__",
            (*existing, *interceptors),
        )

        return target

    return decorator