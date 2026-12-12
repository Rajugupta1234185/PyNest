
import asyncio

import pytest
from httpx import ASGITransport, AsyncClient

from pynest import (
    Container,
    Controller,
    Injectable,
    Module,
    Get,
    create_fastapi_app,
)


events = []


@Injectable(scope="request")
class RequestService:

    def __init__(self):
        self.instance_id = id(self)

    async def on_init(self):
        events.append(("init", self.instance_id))

    async def on_destroy(self):
        events.append(("destroy", self.instance_id))


@Controller("/requests")
class RequestController:

    def __init__(self, service: RequestService):
        self.service = service

    @Get("/")
    async def get_request(self):
        # Yield control to allow other requests to execute.
        await asyncio.sleep(0.01)

        return {
            "instance_id": self.service.instance_id,
        }


@Module(
    controllers=[RequestController],
    providers=[RequestService],
)
class AppModule:
    pass


@pytest.mark.asyncio
async def test_concurrent_requests_have_isolated_instances():

    events.clear()

    app = create_fastapi_app(
        Container(),
        modules=[AppModule],
    )

    transport = ASGITransport(app=app)

    async with AsyncClient(
        transport=transport,
        base_url="http://test",
    ) as client:

        responses = await asyncio.gather(
            *[
                client.get("/requests/")
                for _ in range(10)
            ]
        )

    # All requests should succeed.
    assert all(
        response.status_code == 200
        for response in responses
    )

    # Every request should receive a unique instance.
    instance_ids = [
        response.json()["instance_id"]
        for response in responses
    ]

    assert len(set(instance_ids)) == 10

    # Every instance should initialize exactly once.
    initialized = [
        event[1]
        for event in events
        if event[0] == "init"
    ]

    assert len(initialized) == 10
    assert len(set(initialized)) == 10

    # Every instance should be destroyed exactly once.
    destroyed = [
        event[1]
        for event in events
        if event[0] == "destroy"
    ]

    assert len(destroyed) == 10
    assert set(initialized) == set(destroyed)
