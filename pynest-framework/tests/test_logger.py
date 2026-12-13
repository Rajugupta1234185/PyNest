import io
import json
import logging

import pytest

from pynest.logger import (
    LoggerModule,
    LoggerOptions,
    LoggerService,
)


@pytest.fixture
def output():
    return io.StringIO()


@pytest.fixture
def logger(output):
    return LoggerService(
        LoggerOptions(
            level="VERBOSE",
            stream=output,
            include_timestamp=False,
        )
    )


def test_logger_module_returns_dynamic_module():
    module = LoggerModule.for_root()

    assert module.module is LoggerModule
    assert LoggerService in module.exports
    assert module.global_module is False


def test_logger_module_global_registration():
    module = LoggerModule.for_root(global_module=True)

    assert module.global_module is True


def test_logger_module_registers_options_and_service():
    module = LoggerModule.for_root(level="DEBUG")

    providers = module.providers

    assert len(providers) == 2
    assert providers[0].use_value.level == "DEBUG"
    assert providers[1].provide is LoggerService
    assert providers[1].inject


def test_log(logger, output):
    logger.log("Application started")

    assert "[INFO]" in output.getvalue()
    assert "Application started" in output.getvalue()


def test_error(logger, output):
    logger.error("Something failed")

    assert "[ERROR]" in output.getvalue()
    assert "Something failed" in output.getvalue()


def test_warn(logger, output):
    logger.warn("Warning message")

    assert "[WARNING]" in output.getvalue()


def test_debug(logger, output):
    logger.debug("Debug message")

    assert "[DEBUG]" in output.getvalue()


def test_verbose(logger, output):
    logger.verbose("Verbose message")

    assert "[VERBOSE]" in output.getvalue()


def test_context(logger, output):
    contextual_logger = logger.child("UsersService")

    contextual_logger.log("Fetching users")

    assert "[UsersService]" in output.getvalue()


def test_explicit_context(logger, output):
    logger.log(
        "Fetching users",
        context="UsersService",
    )

    assert "[UsersService]" in output.getvalue()


def test_child_logger_does_not_change_parent_context(
    logger,
    output,
):
    child = logger.child("UsersService")

    child.log("Child message")
    logger.log("Parent message")

    lines = output.getvalue().splitlines()

    assert "[UsersService]" in lines[0]
    assert "[UsersService]" not in lines[1]


def test_set_context(logger, output):
    logger.set_context("AuthService")
    logger.log("User authenticated")

    assert "[AuthService]" in output.getvalue()


def test_invalid_context(logger):
    with pytest.raises(ValueError):
        logger.set_context("")


def test_debug_level_filters_lower_levels(output):
    logger = LoggerService(
        LoggerOptions(
            level="DEBUG",
            stream=output,
            include_timestamp=False,
        )
    )

    logger.verbose("Hidden")
    logger.debug("Visible")

    content = output.getvalue()

    assert "Hidden" not in content
    assert "Visible" in content

    logger.on_destroy()


def test_error_level_filters_info(output):
    logger = LoggerService(
        LoggerOptions(
            level="ERROR",
            stream=output,
            include_timestamp=False,
        )
    )

    logger.log("Hidden")
    logger.warn("Hidden too")
    logger.error("Visible")

    content = output.getvalue()

    assert "Hidden" not in content
    assert "Hidden too" not in content
    assert "Visible" in content

    logger.on_destroy()


def test_json_format(output):
    logger = LoggerService(
        LoggerOptions(
            level="INFO",
            json_format=True,
            stream=output,
            include_timestamp=False,
        )
    )

    logger.log(
        "User created",
        context="UsersService",
        extra={"user_id": 123},
    )

    data = json.loads(output.getvalue())

    assert data["level"] == "info"
    assert data["message"] == "User created"
    assert data["context"] == "UsersService"
    assert data["data"]["user_id"] == 123

    logger.on_destroy()


def test_json_timestamp(output):
    logger = LoggerService(
        LoggerOptions(
            json_format=True,
            stream=output,
            include_timestamp=True,
        )
    )

    logger.log("Timestamp test")

    data = json.loads(output.getvalue())

    assert "timestamp" in data

    logger.on_destroy()


def test_console_timestamp(output):
    logger = LoggerService(
        LoggerOptions(
            stream=output,
            include_timestamp=True,
        )
    )

    logger.log("Timestamp test")

    assert "INFO" in output.getvalue()
    assert "Timestamp test" in output.getvalue()

    logger.on_destroy()


def test_structured_extra(output):
    logger = LoggerService(
        LoggerOptions(
            json_format=True,
            stream=output,
            include_timestamp=False,
        )
    )

    logger.log(
        "Request completed",
        extra={
            "status_code": 200,
            "duration_ms": 25,
        },
    )

    data = json.loads(output.getvalue())

    assert data["data"]["status_code"] == 200
    assert data["data"]["duration_ms"] == 25

    logger.on_destroy()


def test_exception_logging(output):
    logger = LoggerService(
        LoggerOptions(
            json_format=True,
            stream=output,
            include_timestamp=False,
        )
    )

    try:
        raise ValueError("Invalid user")
    except ValueError:
        logger.error(
            "User operation failed",
            exc_info=True,
        )

    data = json.loads(output.getvalue())

    assert "exception" in data
    assert "ValueError" in data["exception"]
    assert "Invalid user" in data["exception"]

    logger.on_destroy()


def test_non_string_message(logger, output):
    logger.log({"user_id": 123})

    assert "user_id" in output.getvalue()


@pytest.mark.parametrize(
    "level",
    [
        "INVALID",
        "TRACE",
        "",
    ],
)
def test_invalid_log_level(level):
    with pytest.raises(ValueError):
        LoggerModule.for_root(level=level)


def test_invalid_level_type():
    with pytest.raises(TypeError):
        LoggerModule.for_root(level=123)


def test_invalid_json_format():
    with pytest.raises(TypeError):
        LoggerModule.for_root(json_format="yes")


def test_invalid_timestamp_option():
    with pytest.raises(TypeError):
        LoggerModule.for_root(include_timestamp=1)


def test_invalid_logger_name():
    with pytest.raises(ValueError):
        LoggerModule.for_root(name="")


def test_logger_cleanup(output):
    logger = LoggerService(
        LoggerOptions(stream=output)
    )

    underlying_logger = logger._logger
    handler = logger._handler

    assert handler in underlying_logger.handlers

    logger.on_destroy()

    assert handler not in underlying_logger.handlers


def test_cleanup_does_not_remove_shared_handler(output):
    parent = LoggerService(
        LoggerOptions(stream=output)
    )

    child = parent.child("Child")

    handler = parent._handler

    child.on_destroy()

    assert handler in parent._logger.handlers

    parent.on_destroy()

    assert handler not in parent._logger.handlers