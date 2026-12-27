from sqlalchemy import select
from users.models.user import User


class UserRepository:
    def __init__(self, session_factory):
        self.session_factory = session_factory

    def find_by_email(self, email: str):
        with self.session_factory() as session:
            return session.scalar(select(User).where(User.email == email))

    def create(self, email: str, password_hash: str):
        with self.session_factory() as session:
            user = User(email=email, password_hash=password_hash)
            session.add(user)
            session.commit()
            session.refresh(user)
            return user
