
from dataclasses import dataclass


@dataclass(frozen=True)
class DatabaseConnectionToken:
    name: str

    # The module registry uses this marker to detect duplicate
    # database connection registrations without importing this package.
    __pynest_unique_provider__ = True


@dataclass(frozen=True)
class DatabaseServiceToken:
    name: str

    __pynest_unique_provider__ = True


@dataclass(frozen=True)
class DatabaseOptionsToken:
    name: str


def _validate_name(name: str):
    if not isinstance(name, str) or not name.strip():
        raise ValueError(
            "Database connection name must be a non-empty string."
        )


def get_connection_token(name: str = "default"):
    _validate_name(name)
    return DatabaseConnectionToken(name)


def get_database_service_token(name: str = "default"):
    _validate_name(name)
    return DatabaseServiceToken(name)
