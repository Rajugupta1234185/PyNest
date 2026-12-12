
from pynest.core.execution_context import ExecutionContext


class UserController:

    def get_profile(self):
        pass


class FakeRequest:
    method = "GET"
    url = "/users/profile"


class FakeResponse:
    status_code = 200


def test_execution_context_returns_controller_class():

    context = ExecutionContext(
        controller_class=UserController,
        handler=UserController.get_profile,
    )

    assert context.get_class() is UserController


def test_execution_context_returns_handler():

    handler = UserController.get_profile

    context = ExecutionContext(
        controller_class=UserController,
        handler=handler,
    )

    assert context.get_handler() is handler


def test_execution_context_returns_http_request():

    request = FakeRequest()

    context = ExecutionContext(
        controller_class=UserController,
        handler=UserController.get_profile,
        request=request,
    )

    http_context = context.switch_to_http()

    assert http_context.get_request() is request


def test_execution_context_returns_http_response():

    response = FakeResponse()

    context = ExecutionContext(
        controller_class=UserController,
        handler=UserController.get_profile,
        response=response,
    )

    http_context = context.switch_to_http()

    assert http_context.get_response() is response
