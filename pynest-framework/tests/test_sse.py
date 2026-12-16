
import pytest
from fastapi.testclient import TestClient

from pynest import (
    Container,
    Controller,
    Module,
    Sse,
    SSEvent,
    create_fastapi_app,
)

from pynest.core.route_explorer import RouteExplorer
from pynest.core.sse import encode_sse_event


def test_sse_decorator_creates_get_route():

    @Controller("/events")
    class EventController:

        @Sse("/")
        async def events(self):
            async def stream():
                yield "hello"

            return stream()

    routes = RouteExplorer().explore(EventController)

    assert len(routes) == 1
    assert routes[0].method == "GET"
    assert routes[0].path == "/events/"
    assert routes[0].response_type == "sse"


def test_encode_sse_event():

    event = SSEvent(
        data={"message": "hello"},
        event="notification",
        id="event-1",
        retry=3000,
    )

    result = encode_sse_event(event)

    assert result.decode() == (
        "id: event-1\n"
        "event: notification\n"
        "retry: 3000\n"
        'data: {"message":"hello"}\n'
        "\n"
    )


def test_encode_multiline_sse_data():

    result = encode_sse_event(
        SSEvent(data="first line\nsecond line")
    )

    assert result.decode() == (
        "data: first line\n"
        "data: second line\n"
        "\n"
    )


def test_encode_sse_comment():

    result = encode_sse_event(
        SSEvent(
            data="hello",
            comment="heartbeat",
        )
    )

    assert result.decode() == (
        ": heartbeat\n"
        "data: hello\n"
        "\n"
    )


@pytest.mark.parametrize(
    "event",
    [
        SSEvent(data="hello", id="bad\nid"),
        SSEvent(data="hello", event="bad\nevent"),
        SSEvent(data="hello", id="bad\0id"),
        SSEvent(data="hello", retry=-1),
        SSEvent(data="hello", retry=True),
    ],
)
def test_invalid_sse_event_is_rejected(event):

    with pytest.raises((TypeError, ValueError)):
        encode_sse_event(event)


def test_fastapi_streams_sse_events():

    @Controller("/events")
    class EventController:

        @Sse("/")
        async def events(self):

            async def stream():
                yield SSEvent(
                    data={"message": "hello"},
                    event="notification",
                    id="1",
                )

                yield {"message": "second"}

            return stream()

    @Module(controllers=[EventController])
    class EventModule:
        pass

    app = create_fastapi_app(
        container=Container(),
        modules=[EventModule],
    )

    with TestClient(app) as client:
        response = client.get("/events/")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith(
        "text/event-stream"
    )
    assert response.headers["cache-control"] == "no-cache"
    assert response.headers["x-accel-buffering"] == "no"

    assert response.text == (
        "id: 1\n"
        "event: notification\n"
        'data: {"message":"hello"}\n'
        "\n"
        'data: {"message":"second"}\n'
        "\n"
    )


def test_sse_stream_closes_generator():

    state = {"closed": False}

    @Controller("/events")
    class EventController:

        @Sse("/")
        async def events(self):

            async def stream():
                try:
                    yield "hello"
                finally:
                    state["closed"] = True

            return stream()

    @Module(controllers=[EventController])
    class EventModule:
        pass

    app = create_fastapi_app(
        container=Container(),
        modules=[EventModule],
    )

    with TestClient(app) as client:
        response = client.get("/events/")

    assert response.status_code == 200
    assert state["closed"] is True


def test_sse_rejects_non_iterable_result():

    @Controller("/events")
    class EventController:

        @Sse("/")
        async def events(self):
            return {"message": "not a stream"}

    @Module(controllers=[EventController])
    class EventModule:
        pass

    app = create_fastapi_app(
        container=Container(),
        modules=[EventModule],
    )

    with TestClient(app) as client:
        with pytest.raises(TypeError):
            client.get("/events/")
