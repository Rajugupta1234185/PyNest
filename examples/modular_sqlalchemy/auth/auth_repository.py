from sqlalchemy import select
from auth.models.auth_audit import AuthAudit


class AuthRepository:
    def __init__(self, session_factory):
        self.session_factory = session_factory

    def record_attempt(self, subject: str):
        with self.session_factory() as session:
            row = AuthAudit(subject=subject)
            session.add(row)
            session.commit()
            session.refresh(row)
            return row

    def list_attempts(self):
        with self.session_factory() as session:
            return session.scalars(select(AuthAudit)).all()
