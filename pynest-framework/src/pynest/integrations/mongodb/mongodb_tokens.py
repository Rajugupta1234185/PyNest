
from dataclasses import dataclass

from pynest.database import get_connection_token


def get_mongodb_client_token(name: str = "default"):
    return get_connection_token(name)


@dataclass(frozen=True)
class MongoDBDatabaseToken:
    name: str
    database: str

    __pynest_unique_provider__ = True


def get_mongodb_database_token(
    name: str = "default",
    database: str = "",
):
    if not isinstance(name, str) or not name.strip():
        raise ValueError("MongoDB connection name must be non-empty.")

    if not isinstance(database, str) or not database.strip():
        raise ValueError("MongoDB database name must be non-empty.")

    return MongoDBDatabaseToken(
        name=name,
        database=database,
    )
