from pynest import Controller, Get


@Controller("/auth")
class AuthController:
    def __init__(self, service):
        self.service = service

    @Get("/attempt/{subject}")
    def record_attempt(self, subject: str):
        return self.service.record_attempt(subject)
