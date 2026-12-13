import logging
import sys
from dataclasses import dataclass
from typing import Any, TextIO

from pynest.logger.formatters import (
    ConsoleFormatter,
    JsonFormatter,
)


VERBOSE_LEVEL = 5

logging.addLevelName(VERBOSE_LEVEL, "VERBOSE")


@dataclass(frozen=True)
class LoggerOptions:
    level: str = "INFO"
    json_format: bool = False
    include_timestamp: bool = True
    name: str = "pynest"
    stream: TextIO | None = None


class LoggerService:

    LEVELS = {
        "VERBOSE": VERBOSE_LEVEL,
        "DEBUG": logging.DEBUG,
        "INFO": logging.INFO,
        "LOG": logging.INFO,
        "WARN": logging.WARNING,
        "WARNING": logging.WARNING,
        "ERROR": logging.ERROR,
        "CRITICAL": logging.CRITICAL,
    }

    def __init__(
        self,
        options: LoggerOptions | None = None,
        *,
        context: str | None = None,
        _logger: logging.Logger | None = None,
        _handler: logging.Handler | None = None,
    ):
        self.options = options or LoggerOptions()
        self.context = context

        self._validate_options(self.options)

        self._logger = _logger or logging.getLogger(
            self.options.name
        )

        self._handler = _handler
        self._owns_handler = False

        if self._handler is None:
            self._configure_logger()

    @classmethod
    def _validate_options(cls, options):
        if not isinstance(options.level, str):
            raise TypeError("Logger level must be a string")

        if options.level.upper() not in cls.LEVELS:
            raise ValueError(
                f"Invalid logger level: {options.level!r}. "
                f"Allowed levels: {', '.join(cls.LEVELS)}"
            )

        if not isinstance(options.name, str) or not options.name.strip():
            raise ValueError("Logger name cannot be empty")

        if not isinstance(options.json_format, bool):
            raise TypeError("json_format must be a boolean")

        if not isinstance(options.include_timestamp, bool):
            raise TypeError("include_timestamp must be a boolean")

    def _configure_logger(self):
        self._logger.setLevel(
            self.LEVELS[self.options.level.upper()]
        )

        self._logger.propagate = False

        handler = logging.StreamHandler(
            self.options.stream or sys.stderr
        )

        if self.options.json_format:
            formatter = JsonFormatter(
                include_timestamp=self.options.include_timestamp
            )
        else:
            formatter = ConsoleFormatter(
                include_timestamp=self.options.include_timestamp
            )

        handler.setFormatter(formatter)

        self._logger.addHandler(handler)

        self._handler = handler
        self._owns_handler = True

    def _log(
        self,
        level: int,
        message: Any,
        *,
        context: str | None = None,
        exc_info=False,
        extra: dict | None = None,
        stack_info=False,
    ):
        if not isinstance(message, str):
            message = str(message)

        structured_data = extra

        record_extra = {
            "context": context or self.context,
            "structured_data": structured_data,
        }

        self._logger.log(
            level,
            message,
            extra=record_extra,
            exc_info=exc_info,
            stack_info=stack_info,
        )

    def log(self, message, *, context=None, extra=None):
        self._log(
            logging.INFO,
            message,
            context=context,
            extra=extra,
        )

    def error(
        self,
        message,
        *,
        context=None,
        exc_info=False,
        extra=None,
    ):
        self._log(
            logging.ERROR,
            message,
            context=context,
            exc_info=exc_info,
            extra=extra,
        )

    def warn(self, message, *, context=None, extra=None):
        self._log(
            logging.WARNING,
            message,
            context=context,
            extra=extra,
        )

    def debug(self, message, *, context=None, extra=None):
        self._log(
            logging.DEBUG,
            message,
            context=context,
            extra=extra,
        )

    def verbose(self, message, *, context=None, extra=None):
        self._log(
            VERBOSE_LEVEL,
            message,
            context=context,
            extra=extra,
        )

    def critical(self, message, *, context=None, exc_info=False):
        self._log(
            logging.CRITICAL,
            message,
            context=context,
            exc_info=exc_info,
        )

    def set_context(self, context: str):
        if not isinstance(context, str) or not context.strip():
            raise ValueError("Logger context cannot be empty")

        self.context = context

    def child(self, context: str):
        if not isinstance(context, str) or not context.strip():
            raise ValueError("Logger context cannot be empty")

        return LoggerService(
            self.options,
            context=context,
            _logger=self._logger,
            _handler=self._handler,
        )

    def on_destroy(self):
        if self._owns_handler and self._handler is not None:
            self._logger.removeHandler(self._handler)
            self._handler.close()
            self._handler = None