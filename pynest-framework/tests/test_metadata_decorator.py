
from pynest import SetMetadata, Controller, Get


def test_set_metadata_on_method():

    class UserController:

        @SetMetadata("roles", ["admin"])
        @Get("/admin")
        def admin(self):
            return {"message": "admin"}

    metadata = UserController.admin.__pynest_metadata__

    assert metadata["roles"] == ["admin"]


def test_multiple_metadata_values():

    class UserController:

        @SetMetadata("roles", ["admin"])
        @SetMetadata("permission", "delete_user")
        @Get("/admin")
        def admin(self):
            return {"message": "admin"}

    metadata = UserController.admin.__pynest_metadata__

    assert metadata["roles"] == ["admin"]
    assert metadata["permission"] == "delete_user"


def test_set_metadata_on_controller():

    @SetMetadata("version", "v1")
    @Controller("/users")
    class UserController:
        pass

    metadata = UserController.__pynest_metadata__

    assert metadata["version"] == "v1"
