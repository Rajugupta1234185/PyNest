
from types import SimpleNamespace

from fastapi.testclient import TestClient

from pynest import (
    Container,
    Controller,
    Module,
    Get,
    UseGuards,
    SetMetadata,
    create_fastapi_app,
)

from pynest.core.guards import CanActivate
from pynest.core.roles_guard import RolesGuard


class AuthGuard(CanActivate):

    def can_activate(self, context):
        request = context.switch_to_http().get_request()

        # Simulate an authenticated user.
        request.state.user = SimpleNamespace(
            roles=["user"]
        )

        return True


@UseGuards(AuthGuard, RolesGuard)
@Controller("/admin")
class AdminController:

    @SetMetadata("roles", ["admin"])
    @Get("/")
    def dashboard(self):
        return {"message": "Admin dashboard"}


@Module(
    controllers=[AdminController],
    providers=[AuthGuard, RolesGuard],
)
class AppModule:
    pass


def test_normal_user_cannot_access_admin_route():

    app = create_fastapi_app(
        Container(),
        modules=[AppModule],
    )

    with TestClient(app) as client:
        response = client.get("/admin/")

    assert response.status_code == 403

    assert response.json() == {
        "detail": "Forbidden"
    }


def test_admin_can_access_admin_route():

    class AdminAuthGuard(CanActivate):

        def can_activate(self, context):
            request = context.switch_to_http().get_request()

            request.state.user = SimpleNamespace(
                roles=["admin"]
            )

            return True

    @UseGuards(AdminAuthGuard, RolesGuard)
    @Controller("/admin-access")
    class AdminAccessController:

        @SetMetadata("roles", ["admin"])
        @Get("/")
        def dashboard(self):
            return {"message": "Admin dashboard"}

    @Module(
        controllers=[AdminAccessController],
        providers=[AdminAuthGuard, RolesGuard],
    )
    class AdminModule:
        pass

    app = create_fastapi_app(
        Container(),
        modules=[AdminModule],
    )

    with TestClient(app) as client:
        response = client.get("/admin-access/")

    assert response.status_code == 200
    assert response.json() == {
        "message": "Admin dashboard"
    }


def test_route_level_roles_override_controller_roles():

    class UserAuthGuard(CanActivate):

        def can_activate(self, context):
            request = context.switch_to_http().get_request()

            request.state.user = SimpleNamespace(
                roles=["user"]
            )

            return True

    @UseGuards(UserAuthGuard, RolesGuard)
    @Controller("/accounts")
    class AccountController:

        @SetMetadata("roles", ["admin"])
        @Get("/admin")
        def admin(self):
            return {"message": "Admin area"}

        @SetMetadata("roles", ["user"])
        @Get("/profile")
        def profile(self):
            return {"message": "User profile"}

    @Module(
        controllers=[AccountController],
        providers=[UserAuthGuard, RolesGuard],
    )
    class AccountModule:
        pass

    app = create_fastapi_app(
        Container(),
        modules=[AccountModule],
    )

    with TestClient(app) as client:
        admin_response = client.get("/accounts/admin")
        profile_response = client.get("/accounts/profile")

    assert admin_response.status_code == 403

    assert profile_response.status_code == 200
    assert profile_response.json() == {
        "message": "User profile"
    }