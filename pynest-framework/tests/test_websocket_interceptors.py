
import pytest
from fastapi.testclient import TestClient

from pynest import (
    Container,
    Module,
    WebSocketGateway,
    SubscribeMessage,
    MessageBody,
    UseInterceptors,
    create_fastapi_app,
)

from pynest.core.interceptor import Interceptor


execution_log = []


class GatewayInterceptor(Interceptor):

    async def intercept(self, context, next_handler):
        execution_log.append("gateway_before")

        result = await next_handler()

        execution_log.append("gateway_after")

        return result


class HandlerInterceptor(Interceptor):

    async def intercept(self, context, next_handler):
        execution_log.append("handler_before")

        websocket_context = context.switch_to_websocket()

        assert websocket_context.get_event() == "test"

        data = websocket_context.get_data()

        assert isinstance(data, dict)
        assert isinstance(data.get("message"), str)

        result = await next_handler()

        result["intercepted"] = True

        execution_log.append("handler_after")

        return result


@WebSocketGateway("/ws-interceptors")
@UseInterceptors(GatewayInterceptor)
class InterceptorGateway:

    @SubscribeMessage("test")
    @UseInterceptors(HandlerInterceptor)
    async def handle_message(self, data=MessageBody()):
        execution_log.append("handler")

        return {
            "message": data["message"],
        }


@Module(
    providers=[
        GatewayInterceptor,
        HandlerInterceptor,
    ],
    gateways=[
        InterceptorGateway,
    ],
)
class InterceptorModule:
    pass


@pytest.fixture
def client():
    execution_log.clear()

    container = Container()

    app = create_fastapi_app(
        container,
        modules=[InterceptorModule],
    )

    with TestClient(app) as test_client:
        yield test_client


def test_gateway_and_handler_interceptors_execute_in_order(client):

    with client.websocket_connect("/ws-interceptors") as websocket:
        websocket.send_json({
            "event": "test",
            "data": {
                "message": "hello",
            },
        })

        response = websocket.receive_json()

    assert response == {
        "event": "test",
        "data": {
            "message": "hello",
            "intercepted": True,
        },
    }

    assert execution_log == [
        "gateway_before",
        "handler_before",
        "handler",
        "handler_after",
        "gateway_after",
    ]


def test_interceptors_can_transform_handler_response(client):

    with client.websocket_connect("/ws-interceptors") as websocket:
        websocket.send_json({
            "event": "test",
            "data": {
                "message": "hello",
            },
        })

        response = websocket.receive_json()

    assert response["event"] == "test"

    assert response["data"] == {
        "message": "hello",
        "intercepted": True,
    }


def test_interceptors_execute_for_multiple_messages(client):

    with client.websocket_connect("/ws-interceptors") as websocket:

        for message in ("hello", "second", "third"):

            websocket.send_json({
                "event": "test",
                "data": {
                    "message": message,
                },
            })

            response = websocket.receive_json()

            assert response["event"] == "test"

            assert response["data"] == {
                "message": message,
                "intercepted": True,
            }
