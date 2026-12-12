
from fastapi.testclient import TestClient

from pynest.core.container import Container
from pynest.decorators.controller import Controller
from pynest.decorators.injectable import Injectable
from pynest.decorators.module import Module
from pynest.decorators.http import Get
from pynest.integrations.fastapi import create_fastapi_app


events = []


@Injectable(scope="request")
class RequestService:

    def __init__(self):
        self.instance_id = id(self)

    async def on_init(self):
        events.append(("init", self.instance_id))

    async def on_destroy(self):
        events.append(("destroy", self.instance_id))


@Controller("/request")
class RequestController:

    def __init__(self, service: RequestService):
        self.service = service

    @Get("/")
    def get_request(self):
        return {
            "service_id": self.service.instance_id,
        }


@Module(
    controllers=[RequestController],
    providers=[RequestService],
)
class AppModule:
    pass


def test_request_scoped_service_isolated_between_http_requests():

    events.clear()

    container = Container()

    app = create_fastapi_app(
        container,
        modules=[AppModule],
    )

    with TestClient(app) as client:

        first_response = client.get("/request/")
        second_response = client.get("/request/")

    assert first_response.status_code == 200
    assert second_response.status_code == 200

    first_id = first_response.json()["service_id"]
    second_id = second_response.json()["service_id"]

    assert first_id != second_id

    assert len([
        event for event in events
        if event[0] == "init"
    ]) == 2

    assert len([
        event for event in events
        if event[0] == "destroy"
    ]) == 2



@Injectable(scope="request")
class SharedService:
    pass


@Injectable(scope="request")
class FirstService:

    def __init__(self, shared: SharedService):
        self.shared = shared


@Injectable(scope="request")
class SecondService:

    def __init__(self, shared: SharedService):
        self.shared = shared


@Controller("/shared")
class SharedController:

    def __init__(
        self,
        first: FirstService,
        second: SecondService,
    ):
        self.first = first
        self.second = second

    @Get("/")
    def check_shared(self):
        return {
            "shared": self.first.shared is self.second.shared,
        }


@Module(
    controllers=[SharedController],
    providers=[
        SharedService,
        FirstService,
        SecondService,
    ],
)
class SharedModule:
    pass


def test_request_scoped_dependencies_are_shared_within_request():

    container = Container()

    app = create_fastapi_app(
        container,
        modules=[SharedModule],
    )

    with TestClient(app) as client:
        response = client.get("/shared/")

    assert response.status_code == 200
    assert response.json()["shared"] is True
