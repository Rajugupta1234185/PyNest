
from fastapi.testclient import TestClient

from pynest import (
    Container,
    Module,
    WebSocketGateway,
    SubscribeMessage,
    MessageBody,
    UsePipes,
    create_fastapi_app,
)
from pynest.core.pipe import Pipe


class GatewayPrefixPipe(Pipe):

    async def transform(self, value, metadata):
        assert metadata.parameter_name == "data"
        return f"gateway:{value}"


class UppercasePipe(Pipe):

    async def transform(self, value, metadata):
        return value.upper()


@WebSocketGateway("/ws-pipes")
@UsePipes(GatewayPrefixPipe)
class PipeTestGateway:

    @SubscribeMessage("transform")
    @UsePipes(UppercasePipe)
    async def transform_message(self, data=MessageBody()):
        return {
            "event": "transformed",
            "data": data,
        }


@Module(
    providers=[
        GatewayPrefixPipe,
        UppercasePipe,
    ],
    gateways=[PipeTestGateway],
)
class PipeTestModule:
    pass


def create_client():
    app = create_fastapi_app(
        Container(),
        modules=[PipeTestModule],
    )
    return TestClient(app)


def test_gateway_and_handler_pipes_execute_in_order():
    with create_client() as client:
        with client.websocket_connect("/ws-pipes") as websocket:
            websocket.send_json({
                "event": "transform",
                "data": "hello",
            })

            response = websocket.receive_json()

            assert response == {
                "event": "transformed",
                "data": "GATEWAY:HELLO",
            }


def test_websocket_without_pipes_keeps_original_behavior():
    with create_client() as client:
        with client.websocket_connect("/ws-pipes") as websocket:
            websocket.send_json({
                "event": "transform",
                "data": "hello",
            })

            response = websocket.receive_json()

            assert response["data"] == "GATEWAY:HELLO"
