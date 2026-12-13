
from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass(frozen=True)
class MongoDBOptions:
    name: str = "default"
    uri: str | None = None
    database: str | None = None
    databases: tuple[str, ...] = ()
    use_factory: Callable | None = None
    inject: tuple = ()
    client_options: dict[str, Any] = field(default_factory=dict)
    is_global: bool = False
