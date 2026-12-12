def Catch(*exceptions: type[Exception]):

    def decorator(filter_class):
        filter_class.__pynest_catch_exceptions__ = exceptions
        return filter_class

    return decorator