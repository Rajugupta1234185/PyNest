from pynest.decorators.module import (
    DynamicModule,
    Module,
    Provider,
)

from pynest.logger.logger_service import (
    LoggerOptions,
    LoggerService,
)


LOGGER_OPTIONS = "PYNEST_LOGGER_OPTIONS"


@Module()
class LoggerModule:

    @staticmethod
    def for_root(
        *,
        level: str = "INFO",
        json_format: bool = False,
        include_timestamp: bool = True,
        name: str = "pynest",
        stream=None,
        global_module: bool = False,
    ) -> DynamicModule:

        options = LoggerOptions(
            level=level,
            json_format=json_format,
            include_timestamp=include_timestamp,
            name=name,
            stream=stream,
        )

        # Validate configuration immediately.
        LoggerService._validate_options(options)

        return DynamicModule(
            module=LoggerModule,
            providers=(
                Provider(
                    provide=LOGGER_OPTIONS,
                    use_value=options,
                ),
                Provider(
                    provide=LoggerService,
                    use_factory=lambda config: LoggerService(config),
                    inject=(LOGGER_OPTIONS,),
                ),
            ),
            exports=(LoggerService,),
            global_module=global_module,
        )