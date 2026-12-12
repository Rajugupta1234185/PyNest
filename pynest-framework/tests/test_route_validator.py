
import pytest

from pynest import Controller, Get
from pynest.core.route_explorer import RouteExplorer
from pynest.core.route_validator import RouteValidator
from pynest.core.exceptions import RouteConflictException


def test_validator_accepts_unique_routes():

    @Controller("/users")
    class UserController:

        @Get("/")
        def find_all(self):
            pass

    @Controller("/admin")
    class AdminController:

        @Get("/")
        def find_all(self):
            pass

    explorer = RouteExplorer()

    routes = (
        explorer.explore(UserController)
        + explorer.explore(AdminController)
    )

    assert RouteValidator().validate(routes) is True


def test_validator_rejects_duplicate_routes():

    @Controller("/users")
    class UserController:

        @Get("/")
        def find_all(self):
            pass

    @Controller("/users")
    class AdminController:

        @Get("/")
        def find_all(self):
            pass

    explorer = RouteExplorer()

    routes = (
        explorer.explore(UserController)
        + explorer.explore(AdminController)
    )

    with pytest.raises(RouteConflictException):
        RouteValidator().validate(routes)


def test_validator_allows_different_http_methods():

    @Controller("/users")
    class UserController:

        @Get("/")
        def find_all(self):
            pass

        @Get("/{user_id}")
        def find_one(self, user_id: int):
            pass

    routes = RouteExplorer().explore(UserController)

    assert RouteValidator().validate(routes) is True
