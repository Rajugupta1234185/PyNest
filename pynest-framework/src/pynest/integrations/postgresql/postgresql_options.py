
from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass(frozen=True)
class PostgreSQLOptions:
    name: str = "default"
    dsn: str | None = None
    use_factory: Callable | None = None
    inject: tuple = ()
    options: dict[str, Any] = field(default_factory=dict)
    is_global: bool = False
