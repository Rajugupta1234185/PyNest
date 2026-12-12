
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
    Pipe,
    UsePipes,
    create_fastapi_app,
)

from pynest.core.exceptions import ModuleDefinitionException


events = []


# ============================================================
# SERVICES
# ============================================================

@Injectable()
class PrefixService:

    def get_prefix(self):
        return "injected"


# ============================================================
# PIPES
# ============================================================

class GlobalPipe(Pipe):

    async def transform(self, value, metadata):
        events.append(f"global:{metadata.parameter_name}")
        return f"{value}-global"


class ControllerPipe(Pipe):

    async def transform(self, value, metadata):
        events.append(f"controller:{metadata.parameter_name}")
        return f"{value}-controller"


class RoutePipe(Pipe):

    async def transform(self, value, metadata):
        events.append(f"route:{metadata.parameter_name}")
        return f"{value}-route"


class SyncPipe(Pipe):

    def transform(self, value, metadata):
        return f"{value}-sync"


class AsyncPipe(Pipe):

    async def transform(self, value, metadata):
        return f"{value}-async"


class FirstPipe(Pipe):

    def transform(self, value, metadata):
        events.append("first")
        return f"{value}-first"


class SecondPipe(Pipe):

    def transform(self, value, metadata):
        events.append("second")
        return f"{value}-second"


class DependencyPipe(Pipe):

    def __init__(self, prefix: PrefixService):
        self.prefix = prefix

    def transform(self, value, metadata):
        return f"{self.prefix.get_prefix()}-{value}"


@Injectable(scope="request")
class LifecyclePipe(Pipe):

    def on_init(self):
        events.append("init")

    def transform(self, value, metadata):
        events.append("transform")
        return value

    def on_destroy(self):
        events.append("destroy")


class MetadataPipe(Pipe):

    def transform(self, value, metadata):
        events.append({
            "parameter_name": metadata.parameter_name,
            "annotation": metadata.annotation,
            "controller": metadata.controller.__name__,
            "handler": metadata.handler.__name__,
        })
        return value


class InvalidPipe:
    pass


class FailingPipe(Pipe):

    def transform(self, value, metadata):
        raise ValueError("Pipe transformation failed")


class ExceptionHandlingFilter(ExceptionFilter):

    def catch(self, exception, context):
        return {
            "message": str(exception)
        }


# ============================================================
# CONTROLLERS
# ============================================================

# 1. Global pipe

@Controller("/global-pipe")
class GlobalPipeController:

    @Get("/{value}")
    def get_data(self, value: str):
        return {"value": value}


@Module(controllers=[GlobalPipeController])
class GlobalPipeModule:
    pass


# 2. Controller-level pipe

@UsePipes(ControllerPipe)
@Controller("/controller-pipe")
class ControllerPipeController:

    @Get("/{value}")
    def get_data(self, value: str):
        return {"value": value}


@Module(controllers=[ControllerPipeController])
class ControllerPipeModule:
    pass


# 3. Route-level pipe

@Controller("/route-pipe")
class RoutePipeController:

    @Get("/{value}")
    @UsePipes(RoutePipe)
    def get_data(self, value: str):
        return {"value": value}


@Module(controllers=[RoutePipeController])
class RoutePipeModule:
    pass


# 4. Global, controller and route execution order

@UsePipes(ControllerPipe)
@Controller("/pipe-order")
class PipeOrderController:

    @Get("/{value}")
    @UsePipes(RoutePipe)
    def get_data(self, value: str):
        events.append("handler")
        return {"value": value}


@Module(controllers=[PipeOrderController])
class PipeOrderModule:
    pass


# 5. Multiple pipes

@Controller("/multiple-pipes")
class MultiplePipeController:

    @Get("/{value}")
    @UsePipes(FirstPipe, SecondPipe)
    def get_data(self, value: str):
        return {"value": value}


@Module(controllers=[MultiplePipeController])
class MultiplePipeModule:
    pass


# 6. Sync pipe

@Controller("/sync-pipe")
class SyncPipeController:

    @Get("/{value}")
    @UsePipes(SyncPipe)
    def get_data(self, value: str):
        return {"value": value}


@Module(controllers=[SyncPipeController])
class SyncPipeModule:
    pass


# 7. Async pipe

@Controller("/async-pipe")
class AsyncPipeController:

    @Get("/{value}")
    @UsePipes(AsyncPipe)
    async def get_data(self, value: str):
        return {"value": value}


@Module(controllers=[AsyncPipeController])
class AsyncPipeModule:
    pass


# 8. Query parameter

@Controller("/query-pipe")
class QueryPipeController:

    @Get("/")
    @UsePipes(RoutePipe)
    def get_data(self, search: str):
        return {"search": search}


@Module(controllers=[QueryPipeController])
class QueryPipeModule:
    pass


# 9. Request body

@Controller("/body-pipe")
class BodyPipeController:

    @Get("/")
    @UsePipes(RoutePipe)
    def get_data(self, payload: dict):
        return {"payload": payload}


@Module(controllers=[BodyPipeController])
class BodyPipeModule:
    pass


# 10. Dependency injection

@Controller("/dependency-pipe")
class DependencyPipeController:

    @Get("/{value}")
    @UsePipes(DependencyPipe)
    def get_data(self, value: str):
        return {"value": value}


@Module(
    controllers=[DependencyPipeController],
    providers=[
        PrefixService,
        DependencyPipe,
    ],
)
class DependencyPipeModule:
    pass


# 11. Lifecycle

@Controller("/lifecycle-pipe")
class LifecyclePipeController:

    @Get("/{value}")
    @UsePipes(LifecyclePipe)
    def get_data(self, value: str):
        return {"value": value}


@Module(
    controllers=[LifecyclePipeController],
    providers=[LifecyclePipe],
)
class LifecyclePipeModule:
    pass


# 12. Metadata

@Controller("/metadata-pipe")
class MetadataPipeController:

    @Get("/{value}")
    @UsePipes(MetadataPipe)
    def get_data(self, value: str):
        return {"value": value}


@Module(controllers=[MetadataPipeController])
class MetadataPipeModule:
    pass


# 13. Route isolation

@Controller("/pipe-isolation")
class PipeIsolationController:

    @Get("/with-pipe/{value}")
    @UsePipes(RoutePipe)
    def with_pipe(self, value: str):
        return {"value": value}

    @Get("/without-pipe/{value}")
    def without_pipe(self, value: str):
        return {"value": value}


@Module(controllers=[PipeIsolationController])
class PipeIsolationModule:
    pass


# 14. Exception handling

@UsePipes(FailingPipe)
@Catch(ValueError)
class UnusedFilter(ExceptionHandlingFilter):
    pass


@Controller("/failing-pipe")
class FailingPipeController:

    @Get("/{value}")
    @UsePipes(FailingPipe)
    def get_data(self, value: str):
        return {"value": value}


@Module(controllers=[FailingPipeController])
class FailingPipeModule:
    pass


# ============================================================
# FIXTURES
# ============================================================

@pytest.fixture(autouse=True)
def reset_events():
    events.clear()
    yield
    events.clear()


def create_test_client(
    module,
    pipes=None,
    raise_server_exceptions=True,
):
    app = create_fastapi_app(
        container=Container(),
        modules=[module],
        pipes=pipes,
    )

    return TestClient(
        app,
        raise_server_exceptions=raise_server_exceptions,
    )


# ============================================================
# TESTS
# ============================================================

def test_global_pipe():

    with create_test_client(
        GlobalPipeModule,
        pipes=[GlobalPipe],
    ) as client:
        response = client.get("/global-pipe/test")

    assert response.status_code == 200
    assert response.json() == {
        "value": "test-global"
    }


def test_controller_level_pipe():

    with create_test_client(
        ControllerPipeModule,
    ) as client:
        response = client.get("/controller-pipe/test")

    assert response.status_code == 200
    assert response.json() == {
        "value": "test-controller"
    }


def test_route_level_pipe():

    with create_test_client(
        RoutePipeModule,
    ) as client:
        response = client.get("/route-pipe/test")

    assert response.status_code == 200
    assert response.json() == {
        "value": "test-route"
    }


def test_pipe_execution_order():

    with create_test_client(
        PipeOrderModule,
        pipes=[GlobalPipe],
    ) as client:
        response = client.get("/pipe-order/test")

    assert response.status_code == 200

    assert response.json() == {
        "value": "test-global-controller-route"
    }

    assert events == [
        "global:value",
        "controller:value",
        "route:value",
        "handler",
    ]


def test_multiple_pipes_execute_sequentially():

    with create_test_client(
        MultiplePipeModule,
    ) as client:
        response = client.get("/multiple-pipes/test")

    assert response.status_code == 200

    assert response.json() == {
        "value": "test-first-second"
    }

    assert events == [
        "first",
        "second",
    ]


def test_sync_pipe():

    with create_test_client(
        SyncPipeModule,
    ) as client:
        response = client.get("/sync-pipe/test")

    assert response.status_code == 200
    assert response.json() == {
        "value": "test-sync"
    }


def test_async_pipe():

    with create_test_client(
        AsyncPipeModule,
    ) as client:
        response = client.get("/async-pipe/test")

    assert response.status_code == 200
    assert response.json() == {
        "value": "test-async"
    }


def test_pipe_transforms_query_parameter():

    with create_test_client(
        QueryPipeModule,
    ) as client:
        response = client.get(
            "/query-pipe/",
            params={"search": "python"},
        )

    assert response.status_code == 200

    assert response.json() == {
        "search": "python-route"
    }


def test_pipe_transforms_request_body():

    with create_test_client(
        BodyPipeModule,
    ) as client:
        response = client.request(
            "GET",
            "/body-pipe/",
            json={"name": "Raju"},
        )

    assert response.status_code == 200

    assert response.json() == {
        "payload": "{'name': 'Raju'}-route"
    }


def test_pipe_supports_dependency_injection():

    with create_test_client(
        DependencyPipeModule,
    ) as client:
        response = client.get(
            "/dependency-pipe/test"
        )

    assert response.status_code == 200

    assert response.json() == {
        "value": "injected-test"
    }


def test_pipe_lifecycle_order():

    with create_test_client(
        LifecyclePipeModule,
    ) as client:
        response = client.get(
            "/lifecycle-pipe/test"
        )

    assert response.status_code == 200

    assert response.json() == {
        "value": "test"
    }

    assert events == [
        "init",
        "transform",
        "destroy",
    ]


def test_pipe_receives_parameter_metadata():

    with create_test_client(
        MetadataPipeModule,
    ) as client:
        response = client.get(
            "/metadata-pipe/test"
        )

    assert response.status_code == 200

    assert events == [{
        "parameter_name": "value",
        "annotation": str,
        "controller": "MetadataPipeController",
        "handler": "get_data",
    }]


def test_route_pipe_does_not_affect_other_routes():

    with create_test_client(
        PipeIsolationModule,
    ) as client:

        first = client.get(
            "/pipe-isolation/with-pipe/test"
        )

        second = client.get(
            "/pipe-isolation/without-pipe/test"
        )

    assert first.status_code == 200
    assert second.status_code == 200

    assert first.json() == {
        "value": "test-route"
    }

    assert second.json() == {
        "value": "test"
    }


def test_invalid_global_pipe_validation():

    with pytest.raises(ModuleDefinitionException):

        create_fastapi_app(
            container=Container(),
            pipes=[InvalidPipe],
        )


def test_non_class_global_pipe_validation():

    with pytest.raises(ModuleDefinitionException):

        create_fastapi_app(
            container=Container(),
            pipes=["invalid"],
        )


def test_pipe_exception_propagates():

    with create_test_client(
        FailingPipeModule,
    ) as client:

        with pytest.raises(
            ValueError,
            match="Pipe transformation failed",
        ):
            client.get("/failing-pipe/test")
