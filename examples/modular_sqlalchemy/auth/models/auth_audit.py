from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from database.base import Base


class AuthAudit(Base):
    __tablename__ = "auth_audit"

    id: Mapped[int] = mapped_column(primary_key=True)
    subject: Mapped[str] = mapped_column(String(320))
