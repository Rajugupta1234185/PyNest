
import pytest
from fastapi.testclient import TestClient

from pynest import (
    Catch,
    Container,
    Controller,
    ExceptionFilter,
    Get,
    Injectable,
    Module,
    UseFilters,
    create_fastapi_app,
)


events = []


# --------------------------------------------------
# Request-scoped exception filter
# --------------------------------------------------

@Injectable(scope="request")
@Catch(ValueError)
class LifecycleExceptionFilter(ExceptionFilter):

    def on_init(self):
        events.append("init")

    def catch(self, exception, context):
        events.append("catch")
        return {
            "message": str(exception)
        }

    def on_destroy(self):
        events.append("destroy")


# --------------------------------------------------
# Async lifecycle filter
# --------------------------------------------------

@Injectable(scope="request")
@Catch(TypeError)
class AsyncLifecycleExceptionFilter(ExceptionFilter):

    async def on_init(self):
        events.append("async_init")

    async def catch(self, exception, context):
        events.append("async_catch")
        return {
            "message": str(exception)
        }

    async def on_destroy(self):
        events.append("async_destroy")


# --------------------------------------------------
# Controllers
# --------------------------------------------------

@UseFilters(LifecycleExceptionFilter)
@Controller("/lifecycle")
class LifecycleController:

    @Get("/")
    def get_test(self):
        raise ValueError("lifecycle test")


@UseFilters(AsyncLifecycleExceptionFilter)
@Controller("/async-lifecycle")
class AsyncLifecycleController:

    @Get("/")
    def get_test(self):
        raise TypeError("async lifecycle test")


# --------------------------------------------------
# Module
# --------------------------------------------------

@Module(
    controllers=[
        LifecycleController,
        AsyncLifecycleController,
    ],
    providers=[
        LifecycleExceptionFilter,
        AsyncLifecycleExceptionFilter,
    ],
)
class AppModule:
    pass


# --------------------------------------------------
# Client helper
# --------------------------------------------------

def create_test_client():

    app = create_fastapi_app(
        container=Container(),
        modules=[AppModule],
    )

    return TestClient(
        app,
        raise_server_exceptions=False,
    )


# --------------------------------------------------
# Tests
# --------------------------------------------------

@pytest.fixture(autouse=True)
def reset_events():
    events.clear()
    yield
    events.clear()


def test_exception_filter_lifecycle_order():

    client = create_test_client()

    response = client.get("/lifecycle/")

    assert response.status_code == 500

    assert response.json() == {
        "message": "lifecycle test"
    }

    assert events == [
        "init",
        "catch",
        "destroy",
    ]


def test_exception_filter_async_lifecycle_order():

    client = create_test_client()

    response = client.get("/async-lifecycle/")

    assert response.status_code == 500

    assert response.json() == {
        "message": "async lifecycle test"
    }

    assert events == [
        "async_init",
        "async_catch",
        "async_destroy",
    ]


def test_exception_filter_lifecycle_runs_for_each_request():

    client = create_test_client()

    first_response = client.get("/lifecycle/")
    second_response = client.get("/lifecycle/")

    assert first_response.status_code == 500
    assert second_response.status_code == 500

    assert events == [
        "init",
        "catch",
        "destroy",
        "init",
        "catch",
        "destroy",
    ]
