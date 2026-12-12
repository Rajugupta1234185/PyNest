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