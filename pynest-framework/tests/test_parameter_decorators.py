
import pytest

from pynest import (
    Controller,
    Get,
    Param,
    Query,
    Body,
    Headers,
    Request,
    CurrentUser,
    Ip,
)
from pynest.core.route_explorer import RouteExplorer
from pynest.core.exceptions import ModuleDefinitionException


explorer = RouteExplorer()


@Controller("/users")
class UsersController:

    @Get("/{id}")
    def get_user(
        self,
        id=Param("id"),
        page=Query("page"),
        authorization=Headers("authorization"),
    ):
        pass


@Controller("/profiles")
class ProfilesController:

    @Get("/")
    def get_profile(
        self,
        body=Body(),
        request=Request(),
        user=CurrentUser(),
        ip=Ip(),
    ):
        pass


@Controller("/normal")
class NormalController:

    @Get("/")
    def index(self, page: int = 1):
        pass


@Controller("/invalid")
class InvalidController:

    @Get("/")
    def index(self, user_id=Param(None)):
        pass


def test_discovers_parameter_metadata():

    routes = explorer.explore(UsersController)

    assert len(routes) == 1

    route = routes[0]

    assert route.path == "/users/{id}"

    assert route.parameters["id"].source == "path"
    assert route.parameters["id"].name == "id"

    assert route.parameters["page"].source == "query"
    assert route.parameters["page"].name == "page"

    assert route.parameters["authorization"].source == "headers"
    assert route.parameters["authorization"].name == "authorization"


def test_discovers_all_supported_parameter_sources():

    routes = explorer.explore(ProfilesController)

    assert len(routes) == 1

    parameters = routes[0].parameters

    assert parameters["body"].source == "body"
    assert parameters["request"].source == "request"
    assert parameters["user"].source == "current_user"
    assert parameters["ip"].source == "ip"


def test_normal_parameters_are_not_treated_as_custom_parameters():

    routes = explorer.explore(NormalController)

    assert len(routes) == 1
    assert routes[0].parameters == {}


def test_invalid_path_parameter_name_raises_exception():

    with pytest.raises(ModuleDefinitionException):
        explorer.explore(InvalidController)


def test_controller_without_controller_decorator_raises_exception():

    class UndecoratedController:

        def index(self):
            pass

    with pytest.raises(ModuleDefinitionException):
        explorer.explore(UndecoratedController)


def test_route_without_parameter_decorators():

    @Controller("/health")
    class HealthController:

        @Get("/")
        def health(self):
            return {"status": "ok"}

    routes = explorer.explore(HealthController)

    assert len(routes) == 1
    assert routes[0].parameters == {}


def test_route_definition_preserves_existing_metadata():

    routes = explorer.explore(UsersController)

    route = routes[0]

    assert route.controller is UsersController
    assert route.handler_name == "get_user"
    assert route.method == "GET"
    assert route.path == "/users/{id}"
