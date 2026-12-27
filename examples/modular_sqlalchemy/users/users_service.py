class UsersService:
    def __init__(self, repository):
        self.repository = repository

    def find_by_email(self, email: str):
        return self.repository.find_by_email(email)
