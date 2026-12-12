
import pytest

from pynest import Container, create_fastapi_app
from pynest.core.exceptions import ModuleDefinitionException


class InvalidFilter:
    pass


def test_global_filter_must_extend_exception_filter():

    container = Container()

    with pytest.raises(
        ModuleDefinitionException,
        match="must implement ExceptionFilter",
    ):
        create_fastapi_app(
            container=container,
            exception_filters=[InvalidFilter],
        )

def test_global_filter_must_be_a_class():

    container = Container()

    with pytest.raises(
        ModuleDefinitionException,
        match="must be a class",
    ):
        create_fastapi_app(
            container=container,
            exception_filters=[InvalidFilter()],
        )


from pynest import Catch, ExceptionFilter


@Catch("ValueError")
class InvalidExceptionTypeFilter(ExceptionFilter):

    def catch(self, exception, context):
        return {"message": "handled"}


def test_global_filter_must_declare_valid_exception_types():

    container = Container()

    with pytest.raises(
        ModuleDefinitionException,
        match="invalid exception types",
    ):
        create_fastapi_app(
            container=container,
            exception_filters=[InvalidExceptionTypeFilter],
        )

from pynest import ExceptionFilter


@Catch()
class ValidCatchAllFilter(ExceptionFilter):

    def catch(self, exception, context):
        return {"message": "handled"}


def test_global_catch_all_filter_is_valid():

    container = Container()

    app = create_fastapi_app(
        container=container,
        exception_filters=[ValidCatchAllFilter],
    )

    assert app.state.global_exception_filters == (
        ValidCatchAllFilter,
    )

def test_global_exception_filters_are_stored_on_app_state():

    container = Container()

    app = create_fastapi_app(
        container=container,
        exception_filters=[ValidCatchAllFilter],
    )

    assert hasattr(app.state, "global_exception_filters")
    assert ValidCatchAllFilter in app.state.global_exception_filters