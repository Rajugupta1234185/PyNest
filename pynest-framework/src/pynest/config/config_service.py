
import os
from pathlib import Path
from typing import Any, Callable, Mapping


class ConfigurationException(Exception):
    """Raised when application configuration is invalid."""


def _parse_env_value(value: str) -> str:
    value = value.strip()

    if len(value) >= 2:
        if value[0] == value[-1] and value[0] in ("'", '"'):
            return value[1:-1]

    return value


def load_env_file(path: str | Path) -> dict[str, str]:
    env_path = Path(path)

    if not env_path.exists():
        raise ConfigurationException(
            f"Environment file not found: {env_path}"
        )

    if not env_path.is_file():
        raise ConfigurationException(
            f"Environment path is not a file: {env_path}"
        )

    values = {}

    try:
        lines = env_path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise ConfigurationException(
            f"Could not read environment file: {env_path}"
        ) from exc

    for line_number, raw_line in enumerate(lines, start=1):
        line = raw_line.strip()

        if not line or line.startswith("#"):
            continue

        if line.startswith("export "):
            line = line[7:].strip()

        if "=" not in line:
            raise ConfigurationException(
                f"Invalid environment entry at "
                f"{env_path}:{line_number}"
            )

        key, value = line.split("=", 1)
        key = key.strip()

        if not key:
            raise ConfigurationException(
                f"Empty environment key at "
                f"{env_path}:{line_number}"
            )

        if not key.replace("_", "").isalnum():
            raise ConfigurationException(
                f"Invalid environment key {key!r} "
                f"at {env_path}:{line_number}"
            )

        values[key] = _parse_env_value(value)

    return values


class ConfigService:

    def __init__(
        self,
        values: Mapping[str, Any] | None = None,
    ):
        self._values = dict(values or {})

    def get(
        self,
        key: str,
        default: Any = None,
        cast: Callable | None = None,
    ) -> Any:
        if not isinstance(key, str) or not key:
            raise ValueError("Configuration key must be non-empty.")

        value = self._get_nested(key)

        if value is None:
            return default

        if cast is None:
            return value

        try:
            return cast(value)
        except (TypeError, ValueError) as exc:
            raise ConfigurationException(
                f"Invalid value for configuration key {key!r}: "
                f"{value!r}"
            ) from exc

    def _get_nested(self, key: str) -> Any:
        parts = key.split(".")
        current = self._values

        for part in parts:
            if not isinstance(current, Mapping):
                return None

            if part not in current:
                return None

            current = current[part]

        return current

    def get_or_raise(
        self,
        key: str,
        cast: Callable | None = None,
    ) -> Any:
        value = self.get(key)

        if value is None:
            raise ConfigurationException(
                f"Required configuration key {key!r} is missing."
            )

        if cast is not None:
            try:
                return cast(value)
            except (TypeError, ValueError) as exc:
                raise ConfigurationException(
                    f"Invalid value for configuration key {key!r}: "
                    f"{value!r}"
                ) from exc

        return value

    def get_int(self, key: str, default: int | None = None) -> int | None:
        return self.get(key, default=default, cast=int)

    def get_float(
        self,
        key: str,
        default: float | None = None,
    ) -> float | None:
        return self.get(key, default=default, cast=float)

    def get_bool(
        self,
        key: str,
        default: bool | None = None,
    ) -> bool | None:
        value = self.get(key, default=None)

        if value is None:
            return default

        if isinstance(value, bool):
            return value

        normalized = str(value).strip().lower()

        if normalized in ("true", "1", "yes", "on"):
            return True

        if normalized in ("false", "0", "no", "off"):
            return False

        raise ConfigurationException(
            f"Invalid boolean configuration value for {key!r}: "
            f"{value!r}"
        )

    def has(self, key: str) -> bool:
        return self._get_nested(key) is not None

    def get_all(self) -> dict[str, Any]:
        return dict(self._values)
