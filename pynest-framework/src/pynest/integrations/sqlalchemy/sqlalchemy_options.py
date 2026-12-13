from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass(frozen=True)
class SQLAlchemyOptions:
    name: str = "default"
    url: str | None = None
    use_factory: Callable | None = None
    inject: tuple = ()
    is_async: bool = False
    engine_options: dict[str, Any] = field(default_factory=dict)
    session_options: dict[str, Any] = field(default_factory=dict)
    is_global: bool = False