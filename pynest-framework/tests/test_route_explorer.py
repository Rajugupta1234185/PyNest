
from pynest.decorators import Controller, Get, Post
from pynest.core.route_explorer import RouteExplorer


def test_explore_controller_routes():

    @Controller("/users")
    class UserController:

        @Get("/")
        def find_all(self):
            pass

        @Get("/{user_id}")
        def find_one(self, user_id: int):
            pass

        @Post("/")
        def create(self):
            pass

    explorer = RouteExplorer()
    routes = explorer.explore(UserController)

    assert len(routes) == 3

    assert routes[0].controller is UserController
    assert routes[0].handler_name == "create"
    assert routes[0].method == "POST"
    assert routes[0].path == "/users/"


def test_explorer_skips_undecorated_methods():

    @Controller("/users")
    class UserController:

        @Get("/")
        def find_all(self):
            pass

        def helper(self):
            pass

    routes = RouteExplorer().explore(UserController)

    assert len(routes) == 1


def test_explorer_rejects_non_controller():

    import pytest
    from pynest.core.exceptions import ModuleDefinitionException

    class InvalidController:
        pass

    with pytest.raises(ModuleDefinitionException):
        RouteExplorer().explore(InvalidController)
