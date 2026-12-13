
import os
from pathlib import Path
from typing import Callable, Mapping

from pynest.decorators.module import DynamicModule, Provider, Module

from pynest.config.config_service import (
    ConfigService,
    ConfigurationException,
    load_env_file,
)


def _build_config(
    *,
    env_file: str | Path | None,
    load: tuple[Callable, ...],
    validate: Callable | None,
    override: bool,
) -> ConfigService:
    values = {}

    if env_file is not None:
        file_values = load_env_file(env_file)

        for key, value in file_values.items():
            if override:
                os.environ[key] = value
            else:
                os.environ.setdefault(key, value)

    values.update(os.environ)

    for loader in load:
        if not callable(loader):
            raise ConfigurationException(
                "Every configuration loader must be callable."
            )

        loaded = loader()

        if not isinstance(loaded, Mapping):
            raise ConfigurationException(
                "Configuration loader must return a mapping."
            )

        values.update(loaded)

    if validate is not None:
        if not callable(validate):
            raise ConfigurationException(
                "Configuration validator must be callable."
            )

        validated = validate(dict(values))

        if validated is not None:
            if not isinstance(validated, Mapping):
                raise ConfigurationException(
                    "Configuration validator must return a mapping "
                    "or None."
                )

            values = dict(validated)

    return ConfigService(values)

@Module()
class ConfigModule:

    @classmethod
    def for_root(
        cls,
        *,
        env_file: str | Path | None = ".env",
        is_global: bool = False,
        load: tuple[Callable, ...] = (),
        validate: Callable | None = None,
        override: bool = False,
    ) -> DynamicModule:
        if not isinstance(is_global, bool):
            raise ConfigurationException(
                "is_global must be a boolean."
            )

        if not isinstance(override, bool):
            raise ConfigurationException(
                "override must be a boolean."
            )

        if validate is not None and not callable(validate):
            raise ConfigurationException(
                "validate must be callable."
            )

        loaders = tuple(load)

        for loader in loaders:
            if not callable(loader):
                raise ConfigurationException(
                    "Every configuration loader must be callable."
                )

        def create_config_service():
            return _build_config(
                env_file=env_file,
                load=loaders,
                validate=validate,
                override=override,
            )

        return DynamicModule(
            module=cls,
            providers=(
                Provider(
                    provide=ConfigService,
                    use_factory=create_config_service,
                ),
            ),
            exports=(ConfigService,),
            global_module=is_global,
        )
