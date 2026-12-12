
from fastapi.testclient import TestClient

from pynest import (
    Catch,
    Container,
    Controller,
    ExceptionFilter,
    Get,
    Injectable,
    Module,
    UseFilters,
    create_fastapi_app,
)


# --------------------------------------------------
# Request-scoped service
# --------------------------------------------------

@Injectable(scope="request")
class RequestService:

    def __init__(self):
        self.request_id = id(self)

    def get_request_id(self):
        return self.request_id


# --------------------------------------------------
# Exception filter
# --------------------------------------------------

@Catch(ValueError)
class RequestScopeExceptionFilter(ExceptionFilter):

    def __init__(self, request_service: RequestService):
        self.request_service = request_service

    def catch(self, exception, context):
        return {
            "message": str(exception),
            "filter_request_id": self.request_service.get_request_id(),
        }


# --------------------------------------------------
# Controller
# --------------------------------------------------

@UseFilters(RequestScopeExceptionFilter)
@Controller("/request-scope")
class RequestScopeController:

    def __init__(self, request_service: RequestService):
        self.request_service = request_service

    @Get("/")
    def get_test(self):
        raise ValueError(
            str(self.request_service.get_request_id())
        )


# --------------------------------------------------
# Module
# --------------------------------------------------

@Module(
    controllers=[RequestScopeController],
    providers=[
        RequestService,
        RequestScopeExceptionFilter,
    ],
)
class AppModule:
    pass


# --------------------------------------------------
# Application helper
# --------------------------------------------------

def create_test_client():

    app = create_fastapi_app(
        container=Container(),
        modules=[AppModule],
    )

    return TestClient(
        app,
        raise_server_exceptions=False,
    )


# --------------------------------------------------
# Tests
# --------------------------------------------------

def test_exception_filter_receives_request_scoped_dependency():

    client = create_test_client()

    response = client.get("/request-scope/")

    assert response.status_code == 500

    data = response.json()

    assert data["message"] == str(data["filter_request_id"])


def test_exception_filter_and_controller_share_request_instance():

    client = create_test_client()

    response = client.get("/request-scope/")

    assert response.status_code == 500

    data = response.json()

    controller_request_id = int(data["message"])
    filter_request_id = data["filter_request_id"]

    assert controller_request_id == filter_request_id


def test_separate_requests_receive_different_request_scoped_instances():

    client = create_test_client()

    first_response = client.get("/request-scope/")
    second_response = client.get("/request-scope/")

    assert first_response.status_code == 500
    assert second_response.status_code == 500

    first_id = first_response.json()["filter_request_id"]
    second_id = second_response.json()["filter_request_id"]

    assert first_id != second_id
