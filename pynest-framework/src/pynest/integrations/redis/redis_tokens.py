from pynest.database.database_tokens import get_connection_token


def get_redis_client_token(name: str = "default"):
    if not isinstance(name, str) or not name.strip():
        raise ValueError(
            "Redis connection name must be a non-empty string."
        )

    return get_connection_token(name)