
import pytest

from fastapi.testclient import TestClient

from pynest import (
    Container,
    Controller,
    Get,
    Injectable,
    Middleware,
    Module,
    UseMiddleware,
    create_fastapi_app,
)

from pynest.core.exceptions import ModuleDefinitionException


events = []


# --------------------------------------------------
# Services
# --------------------------------------------------

@Injectable()
class MiddlewareService:

    def get_message(self):
        return "dependency-working"


# --------------------------------------------------
# Middleware implementations
# --------------------------------------------------

class GlobalMiddleware(Middleware):

    async def use(self, request, call_next):
        events.append("global-before")

        response = await call_next(request)

        events.append("global-after")

        return response


class ModuleMiddleware(Middleware):

    async def use(self, request, call_next):
        events.append("module-before")

        response = await call_next(request)

        events.append("module-after")

        return response


class ControllerMiddleware(Middleware):

    async def use(self, request, call_next):
        events.append("controller-before")

        response = await call_next(request)

        events.append("controller-after")

        return response


class RouteMiddleware(Middleware):

    async def use(self, request, call_next):
        events.append("route-before")

        response = await call_next(request)

        events.append("route-after")

        return response


class FirstMiddleware(Middleware):

    async def use(self, request, call_next):
        events.append("first-before")

        response = await call_next(request)

        events.append("first-after")

        return response


class SecondMiddleware(Middleware):

    async def use(self, request, call_next):
        events.append("second-before")

        response = await call_next(request)

        events.append("second-after")

        return response


class ShortCircuitMiddleware(Middleware):

    async def use(self, request, call_next):
        events.append("short-circuit")

        return {"message": "blocked"}


class DependencyMiddleware(Middleware):

    def __init__(self, service: MiddlewareService):
        self.service = service

    async def use(self, request, call_next):
        events.append(self.service.get_message())

        return await call_next(request)


@Injectable(scope="request")
class LifecycleMiddleware(Middleware):

    def on_init(self):
        events.append("middleware-init")

    async def use(self, request, call_next):
        events.append("middleware-use")

        return await call_next(request)

    def on_destroy(self):
        events.append("middleware-destroy")


class InvalidMiddleware:
    pass


# --------------------------------------------------
# Controllers
# --------------------------------------------------

@Controller("/global")
class GlobalController:

    @Get("/")
    def index(self):
        events.append("handler")

        return {"message": "global"}


@UseMiddleware(ControllerMiddleware)
@Controller("/controller")
class ControllerMiddlewareController:

    @Get("/")
    def index(self):
        events.append("handler")

        return {"message": "controller"}


@Controller("/route")
class RouteMiddlewareController:

    @UseMiddleware(RouteMiddleware)
    @Get("/")
    def index(self):
        events.append("handler")

        return {"message": "route"}


@Controller("/order")
class OrderController:

    @Get("/")
    def index(self):
        events.append("handler")

        return {"message": "order"}


@Controller("/multiple")
class MultipleMiddlewareController:

    @Get("/")
    def index(self):
        events.append("handler")

        return {"message": "multiple"}


@Controller("/short")
class ShortCircuitController:

    @Get("/")
    def index(self):
        events.append("handler")

        return {"message": "should-not-execute"}


@Controller("/dependency")
class DependencyController:

    @Get("/")
    def index(self):
        events.append("handler")

        return {"message": "dependency"}


@Controller("/lifecycle")
class LifecycleController:

    @Get("/")
    def index(self):
        events.append("handler")

        return {"message": "lifecycle"}


@Controller("/isolated")
class IsolatedController:

    @Get("/")
    def index(self):
        events.append("isolated-handler")

        return {"message": "isolated"}


@Controller("/configured")
class ConfiguredController:

    @Get("/")
    def index(self):
        events.append("configured-handler")

        return {"message": "configured"}


# --------------------------------------------------
# Modules
# --------------------------------------------------

@Module(
    controllers=[GlobalController],
)
class GlobalModule:
    pass


@Module(
    controllers=[ControllerMiddlewareController],
)
class ControllerMiddlewareModule:
    pass


@Module(
    controllers=[RouteMiddlewareController],
)
class RouteMiddlewareModule:
    pass


@Module(
    controllers=[OrderController],
)
class OrderModule:

    def configure(self, consumer):
        consumer.apply(
            ModuleMiddleware
        ).for_routes("/order/*")


@Module(
    controllers=[MultipleMiddlewareController],
)
class MultipleMiddlewareModule:

    def configure(self, consumer):
        consumer.apply(
            FirstMiddleware,
            SecondMiddleware,
        ).for_routes("/multiple/*")


@Module(
    controllers=[ShortCircuitController],
)
class ShortCircuitModule:
    pass


@Module(
    providers=[MiddlewareService],
    controllers=[DependencyController],
)
class DependencyModule:
    pass


@Module(
    controllers=[LifecycleController],
)
class LifecycleModule:
    pass


@Module(
    controllers=[
        IsolatedController,
        ConfiguredController,
    ],
)
class IsolationModule:

    def configure(self, consumer):
        consumer.apply(
            ModuleMiddleware
        ).for_routes("/configured/*")


# --------------------------------------------------
# Helpers
# --------------------------------------------------

def create_client(
    module,
    middlewares=None,
):

    app = create_fastapi_app(
        container=Container(),
        modules=[module],
        middlewares=middlewares,
    )

    return TestClient(app)


# --------------------------------------------------
# Global middleware
# --------------------------------------------------

def test_global_middleware_executes():

    events.clear()

    with create_client(
        GlobalModule,
        middlewares=[GlobalMiddleware],
    ) as client:

        response = client.get("/global/")

    assert response.status_code == 200

    assert response.json() == {
        "message": "global",
    }

    assert events == [
        "global-before",
        "handler",
        "global-after",
    ]


# --------------------------------------------------
# Controller middleware
# --------------------------------------------------

def test_controller_middleware_executes():

    events.clear()

    with create_client(
        ControllerMiddlewareModule,
    ) as client:

        response = client.get("/controller/")

    assert response.status_code == 200

    assert events == [
        "controller-before",
        "handler",
        "controller-after",
    ]


# --------------------------------------------------
# Route middleware
# --------------------------------------------------

def test_route_middleware_executes():

    events.clear()

    with create_client(
        RouteMiddlewareModule,
    ) as client:

        response = client.get("/route/")

    assert response.status_code == 200

    assert events == [
        "route-before",
        "handler",
        "route-after",
    ]


# --------------------------------------------------
# Module middleware
# --------------------------------------------------

def test_module_middleware_executes():

    events.clear()

    with create_client(
        OrderModule,
    ) as client:

        response = client.get("/order/")

    assert response.status_code == 200

    assert events == [
        "module-before",
        "handler",
        "module-after",
    ]


# --------------------------------------------------
# Middleware execution order
# --------------------------------------------------

def test_global_module_controller_route_order():

    events.clear()

    @UseMiddleware(ControllerMiddleware)
    @Controller("/combined")
    class CombinedController:

        @UseMiddleware(RouteMiddleware)
        @Get("/")
        def index(self):
            events.append("handler")

            return {"message": "combined"}

    @Module(controllers=[CombinedController])
    class CombinedModule:

        def configure(self, consumer):
            consumer.apply(
                ModuleMiddleware
            ).for_routes("/combined/*")

    with create_client(
        CombinedModule,
        middlewares=[GlobalMiddleware],
    ) as client:

        response = client.get("/combined/")

    assert response.status_code == 200

    assert events == [
        "global-before",
        "module-before",
        "controller-before",
        "route-before",
        "handler",
        "route-after",
        "controller-after",
        "module-after",
        "global-after",
    ]


# --------------------------------------------------
# Multiple middleware
# --------------------------------------------------

def test_multiple_middlewares_execute_in_order():

    events.clear()

    with create_client(
        MultipleMiddlewareModule,
    ) as client:

        response = client.get("/multiple/")

    assert response.status_code == 200

    assert events == [
        "first-before",
        "second-before",
        "handler",
        "second-after",
        "first-after",
    ]


# --------------------------------------------------
# Middleware short-circuiting
# --------------------------------------------------

def test_middleware_can_short_circuit_request():

    events.clear()

    with create_client(
        ShortCircuitModule,
        middlewares=[ShortCircuitMiddleware],
    ) as client:

        response = client.get("/short/")

    assert response.status_code == 200

    assert response.json() == {
        "message": "blocked",
    }

    assert events == [
        "short-circuit",
    ]


# --------------------------------------------------
# Dependency injection
# --------------------------------------------------

def test_middleware_supports_dependency_injection():

    events.clear()

    with create_client(
        DependencyModule,
        middlewares=[DependencyMiddleware],
    ) as client:

        response = client.get("/dependency/")

    assert response.status_code == 200

    assert "dependency-working" in events

    assert "handler" in events


# --------------------------------------------------
# Lifecycle
# --------------------------------------------------

def test_middleware_lifecycle():

    events.clear()

    with create_client(
        LifecycleModule,
        middlewares=[LifecycleMiddleware],
    ) as client:

        response = client.get("/lifecycle/")

    assert response.status_code == 200

    assert events == [
        "middleware-init",
        "middleware-use",
        "handler",
        "middleware-destroy",
    ]


# --------------------------------------------------
# Route isolation
# --------------------------------------------------

def test_module_middleware_only_matches_configured_routes():

    events.clear()

    with create_client(
        IsolationModule,
    ) as client:

        configured_response = client.get(
            "/configured/"
        )

        isolated_response = client.get(
            "/isolated/"
        )

    assert configured_response.status_code == 200
    assert isolated_response.status_code == 200

    assert events == [
        "module-before",
        "configured-handler",
        "module-after",
        "isolated-handler",
    ]


# --------------------------------------------------
# Invalid global middleware
# --------------------------------------------------

def test_invalid_global_middleware_raises():

    with pytest.raises(ModuleDefinitionException):

        create_fastapi_app(
            container=Container(),
            middlewares=[InvalidMiddleware],
        )


def test_non_class_global_middleware_raises():

    with pytest.raises(ModuleDefinitionException):

        create_fastapi_app(
            container=Container(),
            middlewares=["invalid"],
        )


# --------------------------------------------------
# Invalid module middleware
# --------------------------------------------------

def test_invalid_module_middleware_raises():

    @Module(controllers=[GlobalController])
    class InvalidModule:

        def configure(self, consumer):
            consumer.apply(
                InvalidMiddleware
            ).for_routes("*")

    with pytest.raises(ModuleDefinitionException):

        create_fastapi_app(
            container=Container(),
            modules=[InvalidModule],
        )


# --------------------------------------------------
# Invalid controller middleware
# --------------------------------------------------

def test_invalid_controller_middleware_raises():

    @UseMiddleware(InvalidMiddleware)
    @Controller("/invalid-controller")
    class InvalidController:

        @Get("/")
        def index(self):
            return {"message": "invalid"}

    @Module(controllers=[InvalidController])
    class InvalidControllerModule:
        pass

    with pytest.raises(ModuleDefinitionException):

        create_fastapi_app(
            container=Container(),
            modules=[InvalidControllerModule],
        )


# --------------------------------------------------
# Invalid route middleware
# --------------------------------------------------

def test_invalid_route_middleware_raises():

    @Controller("/invalid-route")
    class InvalidRouteController:

        @UseMiddleware(InvalidMiddleware)
        @Get("/")
        def index(self):
            return {"message": "invalid"}

    @Module(controllers=[InvalidRouteController])
    class InvalidRouteModule:
        pass

    with pytest.raises(ModuleDefinitionException):

        create_fastapi_app(
            container=Container(),
            modules=[InvalidRouteModule],
        )
