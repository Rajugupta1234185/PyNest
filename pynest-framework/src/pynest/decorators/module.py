from dataclasses import dataclass
from typing import Any, Callable


_UNSET = object()


@dataclass(frozen=True)
class Provider:
    provide: object
    use_class: type | None = None
    use_factory: Callable | None = None
    use_value: Any = _UNSET
    use_existing: object | None = None
    inject: tuple = ()
    scope: str | None = None


@dataclass
class ModuleMetadata:
    providers: tuple = ()
    controllers: tuple = ()
    imports: tuple = ()
    exports: tuple = ()
    gateways: tuple = ()


@dataclass(frozen=True, eq=False)
class DynamicModule:
    module: type
    providers: tuple = ()
    controllers: tuple = ()
    imports: tuple = ()
    exports: tuple = ()
    global_module: bool = False
    gateways: tuple = ()


def Module(
    *,
    providers=(),
    controllers=(),
    imports=(),
    exports=(),
    gateways=(),
):
    metadata = ModuleMetadata(
        providers=tuple(providers),
        controllers=tuple(controllers),
        imports=tuple(imports),
        exports=tuple(exports),
        gateways=tuple(gateways),
    )

    def decorator(module_class):
        module_class.__pynest_module__ = metadata
        return module_class

    return decorator