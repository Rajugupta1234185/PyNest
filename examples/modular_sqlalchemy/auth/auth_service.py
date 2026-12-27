class AuthService:
    def __init__(self, repository):
        self.repository = repository

    def record_attempt(self, subject: str):
        return self.repository.record_attempt(subject)
