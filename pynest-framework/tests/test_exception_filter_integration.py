
from fastapi.testclient import TestClient

from pynest import (
    Container,
    Module,
    Controller,
    Get,
    Catch,
    UseFilters,
    create_fastapi_app,
)
from pynest.core.exception_filter import ExceptionFilter


class UserNotFoundException(Exception):
    pass


@Catch(UserNotFoundException)
class UserNotFoundFilter(ExceptionFilter):

    def catch(self, exception, context):
        return {
            "statusCode": 404,
            "message": str(exception),
        }


@Controller("/users")
class UserController:

    @Get("/")
    @UseFilters(UserNotFoundFilter)
    def get_user(self):
        raise UserNotFoundException("User not found")


@Module(
    controllers=[UserController],
)
class AppModule:
    pass


def test_route_level_exception_filter():

    container = Container()

    app = create_fastapi_app(
        container=container,
        modules=[AppModule],
    )

    client = TestClient(app)

    response = client.get("/users/")

    assert response.status_code == 404

    assert response.json() == {
        "statusCode": 404,
        "message": "User not found",
    }



@Catch(UserNotFoundException)
class ControllerUserNotFoundFilter(ExceptionFilter):

    def catch(self, exception, context):
        return {
            "statusCode": 404,
            "message": "Controller filter handled the exception",
        }


@Controller("/controller-users")
@UseFilters(ControllerUserNotFoundFilter)
class ControllerFilterTestController:

    @Get("/")
    def get_user(self):
        raise UserNotFoundException("User not found")


@Module(
    controllers=[ControllerFilterTestController],
)
class ControllerFilterTestModule:
    pass


def test_controller_level_exception_filter():

    container = Container()

    app = create_fastapi_app(
        container=container,
        modules=[ControllerFilterTestModule],
    )

    client = TestClient(app)

    response = client.get("/controller-users/")

    assert response.status_code == 404

    assert response.json() == {
        "statusCode": 404,
        "message": "Controller filter handled the exception",
    }



@Catch(UserNotFoundException)
class RoutePriorityFilter(ExceptionFilter):

    def catch(self, exception, context):
        return {
            "statusCode": 400,
            "message": "Route filter handled the exception",
        }


@Catch(UserNotFoundException)
class ControllerPriorityFilter(ExceptionFilter):

    def catch(self, exception, context):
        return {
            "statusCode": 500,
            "message": "Controller filter handled the exception",
        }


@Controller("/priority")
@UseFilters(ControllerPriorityFilter)
class FilterPriorityController:

    @Get("/")
    @UseFilters(RoutePriorityFilter)
    def get_user(self):
        raise UserNotFoundException("User not found")


@Module(
    controllers=[FilterPriorityController],
)
class FilterPriorityModule:
    pass


def test_route_filter_has_priority_over_controller_filter():

    container = Container()

    app = create_fastapi_app(
        container=container,
        modules=[FilterPriorityModule],
    )

    client = TestClient(app)

    response = client.get("/priority/")

    assert response.status_code == 400

    assert response.json() == {
        "statusCode": 400,
        "message": "Route filter handled the exception",
    }



class DatabaseConnectionException(Exception):
    pass


@Controller("/unmatched")
@UseFilters(UserNotFoundFilter)
class UnmatchedFilterController:

    @Get("/")
    def get_data(self):
        raise DatabaseConnectionException("Database unavailable")


@Module(
    controllers=[UnmatchedFilterController],
)
class UnmatchedFilterModule:
    pass


def test_unmatched_exception_propagates():

    container = Container()

    app = create_fastapi_app(
        container=container,
        modules=[UnmatchedFilterModule],
    )

    client = TestClient(
        app,
        raise_server_exceptions=False,
    )

    response = client.get("/unmatched/")

    assert response.status_code == 500



@Catch(UserNotFoundException)
class AsyncUserNotFoundFilter(ExceptionFilter):

    async def catch(self, exception, context):
        return {
            "statusCode": 404,
            "message": "Handled by async filter",
        }


@Controller("/async-filter")
class AsyncFilterController:

    @Get("/")
    @UseFilters(AsyncUserNotFoundFilter)
    async def get_user(self):
        raise UserNotFoundException("User not found")


@Module(
    controllers=[AsyncFilterController],
)
class AsyncFilterModule:
    pass


def test_async_exception_filter():

    container = Container()

    app = create_fastapi_app(
        container=container,
        modules=[AsyncFilterModule],
    )

    client = TestClient(app)

    response = client.get("/async-filter/")

    assert response.status_code == 404

    assert response.json() == {
        "statusCode": 404,
        "message": "Handled by async filter",
    }




from fastapi.responses import PlainTextResponse


@Catch(UserNotFoundException)
class CustomResponseFilter(ExceptionFilter):

    def catch(self, exception, context):
        return PlainTextResponse(
            content="Custom error response",
            status_code=404,
        )


@Controller("/custom-response")
class CustomResponseController:

    @Get("/")
    @UseFilters(CustomResponseFilter)
    def get_user(self):
        raise UserNotFoundException("User not found")


@Module(
    controllers=[CustomResponseController],
)
class CustomResponseModule:
    pass


def test_exception_filter_returns_custom_response():

    container = Container()

    app = create_fastapi_app(
        container=container,
        modules=[CustomResponseModule],
    )

    client = TestClient(app)

    response = client.get("/custom-response/")

    assert response.status_code == 404
    assert response.text == "Custom error response"




@Catch()
class CatchAllFilter(ExceptionFilter):

    def catch(self, exception, context):
        return {
            "statusCode": 500,
            "message": "Caught by catch-all filter",
        }


@Controller("/catch-all")
class CatchAllController:

    @Get("/")
    @UseFilters(CatchAllFilter)
    def get_data(self):
        raise DatabaseConnectionException("Database unavailable")


@Module(
    controllers=[CatchAllController],
)
class CatchAllModule:
    pass


def test_catch_all_exception_filter():

    container = Container()

    app = create_fastapi_app(
        container=container,
        modules=[CatchAllModule],
    )

    client = TestClient(app)

    response = client.get("/catch-all/")

    assert response.status_code == 500

    assert response.json() == {
        "statusCode": 500,
        "message": "Caught by catch-all filter",
    }



@Catch(DatabaseConnectionException)
class GlobalDatabaseFilter(ExceptionFilter):

    def catch(self, exception, context):
        return {
            "statusCode": 503,
            "message": "Global filter handled database exception",
        }


@Controller("/global-filter")
class GlobalFilterController:

    @Get("/")
    def get_data(self):
        raise DatabaseConnectionException("Database unavailable")


@Module(
    controllers=[GlobalFilterController],
)
class GlobalFilterModule:
    pass


def test_global_exception_filter():

    container = Container()

    app = create_fastapi_app(
        container=container,
        modules=[GlobalFilterModule],
        exception_filters=[
            GlobalDatabaseFilter,
        ],
    )

    client = TestClient(app)

    response = client.get("/global-filter/")

    assert response.status_code == 503

    assert response.json() == {
        "statusCode": 503,
        "message": "Global filter handled database exception",
    }



@Catch(UserNotFoundException)
class GlobalPriorityFilter(ExceptionFilter):

    def catch(self, exception, context):
        return {
            "statusCode": 503,
            "message": "Global filter",
        }


@Controller("/global-priority")
@UseFilters(ControllerPriorityFilter)
class GlobalPriorityController:

    @Get("/")
    @UseFilters(RoutePriorityFilter)
    def get_user(self):
        raise UserNotFoundException("User not found")


@Module(
    controllers=[GlobalPriorityController],
)
class GlobalPriorityModule:
    pass


def test_route_filter_has_priority_over_controller_and_global():

    container = Container()

    app = create_fastapi_app(
        container=container,
        modules=[GlobalPriorityModule],
        exception_filters=[
            GlobalPriorityFilter,
        ],
    )

    client = TestClient(app)

    response = client.get("/global-priority/")

    assert response.status_code == 400

    assert response.json() == {
        "statusCode": 400,
        "message": "Route filter handled the exception",
    }


@Catch(UserNotFoundException)
class SpecificControllerFilter(ExceptionFilter):

    def catch(self, exception, context):
        return {
            "statusCode": 404,
            "message": "User not found",
        }


@Catch(DatabaseConnectionException)
class SpecificGlobalFilter(ExceptionFilter):

    def catch(self, exception, context):
        return {
            "statusCode": 503,
            "message": "Global database fallback",
        }


@Controller("/global-fallback")
@UseFilters(SpecificControllerFilter)
class GlobalFallbackController:

    @Get("/")
    def get_data(self):
        raise DatabaseConnectionException("Database unavailable")


@Module(
    controllers=[GlobalFallbackController],
)
class GlobalFallbackModule:
    pass


def test_global_filter_handles_unmatched_controller_exception():

    container = Container()

    app = create_fastapi_app(
        container=container,
        modules=[GlobalFallbackModule],
        exception_filters=[
            SpecificGlobalFilter,
        ],
    )

    client = TestClient(app)

    response = client.get("/global-fallback/")

    assert response.status_code == 503

    assert response.json() == {
        "statusCode": 503,
        "message": "Global database fallback",
    }



@Catch()
class GlobalCatchAllFilter(ExceptionFilter):

    def catch(self, exception, context):
        return {
            "statusCode": 500,
            "message": "Global catch-all handled exception",
        }


@Controller("/global-catch-all")
class GlobalCatchAllController:

    @Get("/")
    def get_data(self):
        raise DatabaseConnectionException("Database unavailable")


@Module(
    controllers=[GlobalCatchAllController],
)
class GlobalCatchAllModule:
    pass


def test_global_catch_all_filter():

    container = Container()

    app = create_fastapi_app(
        container=container,
        modules=[GlobalCatchAllModule],
        exception_filters=[
            GlobalCatchAllFilter,
        ],
    )

    client = TestClient(app)

    response = client.get("/global-catch-all/")

    assert response.status_code == 500

    assert response.json() == {
        "statusCode": 500,
        "message": "Global catch-all handled exception",
    }
