from pynest.core.guards import CanActivate


class RolesGuard(CanActivate):

    def can_activate(self, context) -> bool:

        required_roles = context.get_metadata(
            "roles",
            [],
        )

        if not required_roles:
            return True

        request = context.switch_to_http().get_request()

        user = getattr(request.state, "user", None)

        if user is None:
            return False

        user_roles = getattr(user, "roles", [])

        return any(
            role in user_roles
            for role in required_roles
        )