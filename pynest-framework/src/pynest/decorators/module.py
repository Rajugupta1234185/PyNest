
from dataclasses import dataclass


@dataclass
class ModuleMetadata:
    providers: tuple = ()
    controllers: tuple = ()
    imports: tuple = ()
    exports: tuple = ()


def Module(
    *,
    providers=(),
    controllers=(),
    imports=(),
    exports=(),
):
    metadata = ModuleMetadata(
        providers=tuple(providers),
        controllers=tuple(controllers),
        imports=tuple(imports),
        exports=tuple(exports),
    )

    def decorator(module_class):
        module_class.__pynest_module__ = metadata
        return module_class

    return decorator
