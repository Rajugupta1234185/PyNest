from dataclasses import dataclass


@dataclass(frozen=True)
class BeanieOptions:
    database: str
    document_models: tuple
    connection_name: str = "default"