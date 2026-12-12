
import pytest

from pynest.core.exception_filter import ExceptionFilter
from pynest.core.exception_filter_consumer import ExceptionFilterConsumer
from pynest.decorators.catch import Catch


class FakeModuleRegistry:

    async def instantiate_async(
        self,
        module_class,
        filter_class,
        resolution_context=None,
    ):
        return filter_class()


@Catch(ValueError)
class ValidationFilter(ExceptionFilter):

    def catch(self, exception, context):
        return {
            "statusCode": 400,
            "message": str(exception),
        }


@Catch(TypeError)
class TypeFilter(ExceptionFilter):

    def catch(self, exception, context):
        return {
            "statusCode": 422,
            "message": str(exception),
        }


@Catch()
class GlobalFilter(ExceptionFilter):

    def catch(self, exception, context):
        return {
            "statusCode": 500,
            "message": str(exception),
        }


@pytest.fixture
def consumer():
    return ExceptionFilterConsumer(FakeModuleRegistry())


@pytest.mark.asyncio
async def test_matching_filter_is_executed(consumer):

    result = await consumer.handle(
        module_class=object,
        filters=(ValidationFilter,),
        exception=ValueError("Invalid input"),
        context=None,
    )

    assert result == {
        "statusCode": 400,
        "message": "Invalid input",
    }


@pytest.mark.asyncio
async def test_non_matching_filter_is_skipped(consumer):

    result = await consumer.handle(
        module_class=object,
        filters=(ValidationFilter, TypeFilter),
        exception=TypeError("Invalid type"),
        context=None,
    )

    assert result == {
        "statusCode": 422,
        "message": "Invalid type",
    }


@pytest.mark.asyncio
async def test_global_filter_catches_any_exception(consumer):

    result = await consumer.handle(
        module_class=object,
        filters=(GlobalFilter,),
        exception=RuntimeError("Unexpected error"),
        context=None,
    )

    assert result == {
        "statusCode": 500,
        "message": "Unexpected error",
    }


@pytest.mark.asyncio
async def test_unmatched_exception_returns_none(consumer):

    result = await consumer.handle(
        module_class=object,
        filters=(ValidationFilter,),
        exception=RuntimeError("Unexpected error"),
        context=None,
    )

    assert result is None


@pytest.mark.asyncio
async def test_first_matching_filter_wins(consumer):

    result = await consumer.handle(
        module_class=object,
        filters=(ValidationFilter, GlobalFilter),
        exception=ValueError("Invalid input"),
        context=None,
    )

    assert result["statusCode"] == 400


@pytest.mark.asyncio
async def test_async_exception_filter(consumer):

    @Catch(ValueError)
    class AsyncValidationFilter(ExceptionFilter):

        async def catch(self, exception, context):
            return {
                "statusCode": 400,
                "message": str(exception),
            }

    result = await consumer.handle(
        module_class=object,
        filters=(AsyncValidationFilter,),
        exception=ValueError("Async error"),
        context=None,
    )

    assert result == {
        "statusCode": 400,
        "message": "Async error",
    }
