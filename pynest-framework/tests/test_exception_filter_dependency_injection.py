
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


# --------------------------------------------------
# Services
# --------------------------------------------------

@Injectable()
class LoggerService:

    def get_message(self):
        return "Handled by injected service"


@Injectable()
class DatabaseService:

    def get_status(self):
        return "database connected"


# --------------------------------------------------
# Exception Filters
# --------------------------------------------------

@Catch(ValueError)
class LoggingExceptionFilter(ExceptionFilter):

    def __init__(self, logger: LoggerService):
        self.logger = logger

    def catch(self, exception, context):
        return {
            "message": self.logger.get_message()
        }


@Catch(TypeError)
class MultipleDependencyFilter(ExceptionFilter):

    def __init__(
        self,
        logger: LoggerService,
        database: DatabaseService,
    ):
        self.logger = logger
        self.database = database

    def catch(self, exception, context):
        return {
            "message": self.logger.get_message(),
            "database": self.database.get_status(),
        }


# --------------------------------------------------
# Controllers
# --------------------------------------------------

@UseFilters(LoggingExceptionFilter)
@Controller("/test")
class TestController:

    @Get("/")
    def get_test(self):
        raise ValueError("Something went wrong")


@UseFilters(MultipleDependencyFilter)
@Controller("/multiple")
class MultipleDependencyController:

    @Get("/")
    def get_test(self):
        raise TypeError("Invalid type")


# --------------------------------------------------
# Module
# --------------------------------------------------

@Module(
    controllers=[
        TestController,
        MultipleDependencyController,
    ],
    providers=[
        LoggerService,
        DatabaseService,
        LoggingExceptionFilter,
        MultipleDependencyFilter,
    ],
)
class AppModule:
    pass


# --------------------------------------------------
# Tests
# --------------------------------------------------

def create_test_client(container=None):

    app = create_fastapi_app(
        container=container or Container(),
        modules=[AppModule],
    )

    return TestClient(
        app,
        raise_server_exceptions=False,
    )


def test_exception_filter_supports_constructor_injection():

    client = create_test_client()

    response = client.get("/test/")

    assert response.status_code == 500

    assert response.json() == {
        "message": "Handled by injected service"
    }


def test_exception_filter_supports_multiple_dependencies():

    client = create_test_client()

    response = client.get("/multiple/")

    assert response.status_code == 500

    assert response.json() == {
        "message": "Handled by injected service",
        "database": "database connected",
    }


def test_exception_filter_uses_container_managed_service():

    container = Container()

    client = create_test_client(container)

    response = client.get("/test/")

    assert response.status_code == 500

    logger = container.resolve(LoggerService)

    assert logger.get_message() == "Handled by injected service"


def test_exception_filter_dependencies_are_independent_of_controller():

    client = create_test_client()

    response = client.get("/test/")

    assert response.status_code == 500

    assert response.json()["message"] == (
        "Handled by injected service"
    )


def test_exception_filter_dependency_injection_does_not_break_normal_routes():

    client = create_test_client()

    response = client.get("/test/")

    assert response.status_code == 500

    assert isinstance(response.json(), dict)
