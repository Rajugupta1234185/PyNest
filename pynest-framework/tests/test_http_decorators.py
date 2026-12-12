from pynest.decorators.http import Get, Post, Put, Delete, Patch


def test_get_decorator():
    class UserController:
        @Get("/")
        def find_all(self):
            pass

    metadata = UserController.find_all.__pynest_route__

    assert metadata.method == "GET"
    assert metadata.path == "/"


def test_post_decorator():
    class UserController:
        @Post("/")
        def create(self):
            pass

    metadata = UserController.create.__pynest_route__

    assert metadata.method == "POST"
    assert metadata.path == "/"


def test_put_decorator():
    class UserController:
        @Put("/{user_id}")
        def update(self, user_id: int):
            pass

    metadata = UserController.update.__pynest_route__

    assert metadata.method == "PUT"
    assert metadata.path == "/{user_id}"


def test_delete_decorator():
    class UserController:
        @Delete("/{user_id}")
        def delete(self, user_id: int):
            pass

    metadata = UserController.delete.__pynest_route__

    assert metadata.method == "DELETE"


def test_patch_decorator():
    class UserController:
        @Patch("/{user_id}")
        def patch(self, user_id: int):
            pass

    metadata = UserController.patch.__pynest_route__

    assert metadata.method == "PATCH"