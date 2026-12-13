from dataclasses import dataclass


@dataclass(frozen=True)
class BeanieServiceToken:
    connection_name: str
    database: str

    __pynest_unique_provider__ = True


def get_beanie_service_token(
    connection_name: str = "default",
    database: str = "",
):
    if not isinstance(connection_name, str) or not connection_name.strip():
        raise ValueError("Connection name must be non-empty.")

    if not isinstance(database, str) or not database.strip():
        raise ValueError("Database name must be non-empty.")

    return BeanieServiceToken(
        connection_name=connection_name,
        database=database,
    )