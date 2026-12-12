def Public():
    def decorator(target):
        target.__pynest_public__ = True
        return target

    return decorator