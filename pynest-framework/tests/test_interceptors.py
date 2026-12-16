
import pytest

from fastapi.testclient import TestClient

from pynest import (
    Container,
    Module,
    Controller,
    Get,
    Interceptor,
    UseInterceptors,
    create_fastapi_app,
)

from pynest.core.exceptions import ModuleDefinitionException


events = []


# ============================================================
# INTERCEPTORS
# ============================================================

class GlobalInterceptor(Interceptor):

    async def intercept(self, context, next_handler):
        events.append("global_before")
        result = await next_handler()
        events.append("global_after")
        return result


class ControllerInterceptor(Interceptor):

    async def intercept(self, context, next_handler):
        events.append("controller_before")
        result = await next_handler()
        events.append("controller_after")
        return result


class RouteInterceptor(Interceptor):

    async def intercept(self, context, next_handler):
        events.append("route_before")
        result = await next_handler()
        events.append("route_after")
        return result


class ResponseTransformInterceptor(Interceptor):

    async def intercept(self, context, next_handler):
        result = await next_handler()
        result["intercepted"] = True
        return result


class AsyncInterceptor(Interceptor):

    async def intercept(self, context, next_handler):
        events.append("async_before")
        result = await next_handler()
        events.append("async_after")
        return result


class SyncShortCircuitInterceptor(Interceptor):

    def intercept(self, context, next_handler):
        events.append("short_circuit")
        return {"message": "intercepted"}


class FirstGlobalInterceptor(Interceptor):

    async def intercept(self, context, next_handler):
        events.append("first_before")
        result = await next_handler()
        events.append("first_after")
        return result


class SecondGlobalInterceptor(Interceptor):

    async def intercept(self, context, next_handler):
        events.append("second_before")
        result = await next_handler()
        events.append("second_after")
        return result


class ExceptionInterceptor(Interceptor):

    async def intercept(self, context, next_handler):
        events.append("exception_before")

        try:
            return await next_handler()
        except RuntimeError:
            events.append("exception_caught")
            raise


# ============================================================
# CONTROLLERS AND MODULES
# ============================================================

# 1. Global interceptor

@Controller("/global-interceptor")
class GlobalInterceptorController:

    @Get("/")
    async def get_data(self):
        events.append("handler")
        return {"message": "success"}


@Module(
    controllers=[GlobalInterceptorController],
    providers=[GlobalInterceptor],
)
class GlobalInterceptorModule:
    pass


# 2. Controller-level interceptor

@Controller("/controller-interceptor")
@UseInterceptors(ControllerInterceptor)
class ControllerInterceptorController:

    @Get("/")
    async def get_data(self):
        events.append("handler")
        return {"message": "success"}


@Module(
    controllers=[ControllerInterceptorController],
    providers=[ControllerInterceptor],
)
class ControllerInterceptorModule:
    pass


# 3. Route-level interceptor

@Controller("/route-interceptor")
class RouteInterceptorController:

    @Get("/")
    @UseInterceptors(RouteInterceptor)
    async def get_data(self):
        events.append("handler")
        return {"message": "success"}


@Module(
    controllers=[RouteInterceptorController],
    providers=[RouteInterceptor],
)
class RouteInterceptorModule:
    pass


# 4. Global, controller and route execution order

@Controller("/interceptor-order")
@UseInterceptors(ControllerInterceptor)
class InterceptorOrderController:

    @Get("/")
    @UseInterceptors(RouteInterceptor)
    async def get_data(self):
        events.append("handler")
        return {"message": "success"}


@Module(
    controllers=[InterceptorOrderController],
    providers=[
        GlobalInterceptor,
        ControllerInterceptor,
        RouteInterceptor,
    ],
)
class InterceptorOrderModule:
    pass


# 5. Response transformation

@Controller("/transform-interceptor")
class TransformInterceptorController:

    @Get("/")
    @UseInterceptors(ResponseTransformInterceptor)
    async def get_data(self):
        return {"message": "success"}


@Module(
    controllers=[TransformInterceptorController],
    providers=[ResponseTransformInterceptor],
)
class TransformInterceptorModule:
    pass


# 6. Async interceptor

@Controller("/async-interceptor")
class AsyncInterceptorController:

    @Get("/")
    @UseInterceptors(AsyncInterceptor)
    async def get_data(self):
        events.append("handler")
        return {"message": "success"}


@Module(
    controllers=[AsyncInterceptorController],
    providers=[AsyncInterceptor],
)
class AsyncInterceptorModule:
    pass


# 7. Synchronous short-circuit interceptor

@Controller("/short-circuit")
class ShortCircuitController:

    @Get("/")
    @UseInterceptors(SyncShortCircuitInterceptor)
    async def get_data(self):
        events.append("handler")
        return {"message": "original"}


@Module(
    controllers=[ShortCircuitController],
    providers=[SyncShortCircuitInterceptor],
)
class ShortCircuitModule:
    pass


# 8. Multiple global interceptors

@Controller("/multiple-interceptors")
class MultipleInterceptorController:

    @Get("/")
    async def get_data(self):
        events.append("handler")
        return {"message": "success"}


@Module(
    controllers=[MultipleInterceptorController],
    providers=[
        FirstGlobalInterceptor,
        SecondGlobalInterceptor,
    ],
)
class MultipleInterceptorModule:
    pass


# 9. Exception propagation

@Controller("/exception-interceptor")
class ExceptionInterceptorController:

    @Get("/")
    @UseInterceptors(ExceptionInterceptor)
    async def get_data(self):
        events.append("handler")
        raise RuntimeError("Something went wrong")


@Module(
    controllers=[ExceptionInterceptorController],
    providers=[ExceptionInterceptor],
)
class ExceptionInterceptorModule:
    pass


# 10. Route interceptor isolation

@Controller("/route-isolation")
class RouteIsolationController:

    @Get("/with-interceptor")
    @UseInterceptors(RouteInterceptor)
    async def with_interceptor(self):
        events.append("intercepted_handler")
        return {"message": "intercepted"}

    @Get("/without-interceptor")
    async def without_interceptor(self):
        events.append("normal_handler")
        return {"message": "normal"}


@Module(
    controllers=[RouteIsolationController],
    providers=[RouteInterceptor],
)
class RouteIsolationModule:
    pass


# ============================================================
# TESTS
# ============================================================

def test_global_interceptor():

    events.clear()

    app = create_fastapi_app(
        container=Container(),
        modules=[GlobalInterceptorModule],
        interceptors=[GlobalInterceptor],
    )

    with TestClient(app) as client:
        response = client.get("/global-interceptor/")

    assert response.status_code == 200
    assert response.json() == {"message": "success"}

    assert events == [
        "global_before",
        "handler",
        "global_after",
    ]


def test_controller_level_interceptor():

    events.clear()

    app = create_fastapi_app(
        container=Container(),
        modules=[ControllerInterceptorModule],
    )

    with TestClient(app) as client:
        response = client.get("/controller-interceptor/")

    assert response.status_code == 200
    assert response.json() == {"message": "success"}

    assert events == [
        "controller_before",
        "handler",
        "controller_after",
    ]


def test_route_level_interceptor():

    events.clear()

    app = create_fastapi_app(
        container=Container(),
        modules=[RouteInterceptorModule],
    )

    with TestClient(app) as client:
        response = client.get("/route-interceptor/")

    assert response.status_code == 200
    assert response.json() == {"message": "success"}

    assert events == [
        "route_before",
        "handler",
        "route_after",
    ]


def test_interceptor_execution_order():

    events.clear()

    app = create_fastapi_app(
        container=Container(),
        modules=[InterceptorOrderModule],
        interceptors=[GlobalInterceptor],
    )

    with TestClient(app) as client:
        response = client.get("/interceptor-order/")

    assert response.status_code == 200

    assert events == [
        "global_before",
        "controller_before",
        "route_before",
        "handler",
        "route_after",
        "controller_after",
        "global_after",
    ]


def test_interceptor_can_transform_response():

    events.clear()

    app = create_fastapi_app(
        container=Container(),
        modules=[TransformInterceptorModule],
    )

    with TestClient(app) as client:
        response = client.get("/transform-interceptor/")

    assert response.status_code == 200

    assert response.json() == {
        "message": "success",
        "intercepted": True,
    }


def test_async_interceptor():

    events.clear()

    app = create_fastapi_app(
        container=Container(),
        modules=[AsyncInterceptorModule],
    )

    with TestClient(app) as client:
        response = client.get("/async-interceptor/")

    assert response.status_code == 200
    assert response.json() == {"message": "success"}

    assert events == [
        "async_before",
        "handler",
        "async_after",
    ]


def test_sync_interceptor_can_short_circuit():

    events.clear()

    app = create_fastapi_app(
        container=Container(),
        modules=[ShortCircuitModule],
    )

    with TestClient(app) as client:
        response = client.get("/short-circuit/")

    assert response.status_code == 200
    assert response.json() == {"message": "intercepted"}

    assert events == [
        "short_circuit",
    ]


def test_multiple_interceptor_execution_order():

    events.clear()

    app = create_fastapi_app(
        container=Container(),
        modules=[MultipleInterceptorModule],
        interceptors=[
            FirstGlobalInterceptor,
            SecondGlobalInterceptor,
        ],
    )

    with TestClient(app) as client:
        response = client.get("/multiple-interceptors/")

    assert response.status_code == 200

    assert events == [
        "first_before",
        "second_before",
        "handler",
        "second_after",
        "first_after",
    ]


def test_interceptor_can_observe_exception():

    events.clear()

    app = create_fastapi_app(
        container=Container(),
        modules=[ExceptionInterceptorModule],
    )

    with TestClient(app) as client:
        with pytest.raises(
            RuntimeError,
            match="Something went wrong",
        ):
            client.get("/exception-interceptor/")

    assert events == [
        "exception_before",
        "handler",
        "exception_caught",
    ]


def test_route_interceptor_does_not_affect_other_routes():

    events.clear()

    app = create_fastapi_app(
        container=Container(),
        modules=[RouteIsolationModule],
    )

    with TestClient(app) as client:

        intercepted_response = client.get(
            "/route-isolation/with-interceptor"
        )

        normal_response = client.get(
            "/route-isolation/without-interceptor"
        )

    assert intercepted_response.status_code == 200
    assert normal_response.status_code == 200

    assert intercepted_response.json() == {
        "message": "intercepted",
    }

    assert normal_response.json() == {
        "message": "normal",
    }

    assert events == [
        "route_before",
        "intercepted_handler",
        "route_after",
        "normal_handler",
    ]


def test_invalid_global_interceptor_validation():

    with pytest.raises(ModuleDefinitionException):

        create_fastapi_app(
            container=Container(),
            interceptors=[object],
        )
