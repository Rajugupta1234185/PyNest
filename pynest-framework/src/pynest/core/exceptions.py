class PyNestException(Exception):
    pass


class ProviderNotFoundException(PyNestException):
    pass


class CircularDependencyException(PyNestException):
    pass


class DependencyResolutionException(PyNestException):
    pass

class ModuleDefinitionException(Exception):
    pass


class CircularModuleImportException(Exception):
    pass


class ModuleVisibilityException(Exception):
    pass

class RouteConflictException(Exception):
    pass


class WebSocketRateLimitExceeded(Exception):
    def __init__(self, retry_after: int, limit: int = 0):
        self.retry_after = retry_after
        self.limit = limit
        self.remaining = 0
        self.code = "RATE_LIMIT_EXCEEDED"
        super().__init__(
            "Too many requests. Please try again later."
        )
