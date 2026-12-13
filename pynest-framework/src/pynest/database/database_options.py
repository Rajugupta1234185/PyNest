from dataclasses import dataclass
from typing import Any, Callable


_UNSET = object()


@dataclass(frozen=True)
class DatabaseOptions:
    name: str = "default"
    use_factory: Callable | None = None
    use_value: Any = _UNSET
    inject: tuple = ()
    connect: Callable | None = None
    disconnect: Callable | None = None
    scope: str = "singleton"
    is_global: bool = False