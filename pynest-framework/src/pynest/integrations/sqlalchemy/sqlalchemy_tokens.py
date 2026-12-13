from dataclasses import dataclass


@dataclass(frozen=True)
class SQLAlchemySessionFactoryToken:
    name: str

    __pynest_unique_provider__ = True


def _validate_name(name: str):
    if not isinstance(name, str) or not name.strip():
        raise ValueError(
            "SQLAlchemy connection name must be a non-empty string."
        )


def get_sqlalchemy_session_factory_token(
    name: str = "default",
):
    _validate_name(name)
    return SQLAlchemySessionFactoryToken(name)