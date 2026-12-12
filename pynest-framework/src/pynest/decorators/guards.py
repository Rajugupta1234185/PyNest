
def UseGuards(*guards: type):

    def decorator(target):

        existing_guards = list(
            getattr(target, "__pynest_guards__", [])
        )

        existing_guards.extend(guards)

        target.__pynest_guards__ = tuple(existing_guards)

        return target

    return decorator
