from pynest import Controller, Get


@Controller("/users")
class UsersController:
    def __init__(self, service):
        self.service = service

    @Get("/{email}")
    def get_user(self, email: str):
        return self.service.find_by_email(email)
