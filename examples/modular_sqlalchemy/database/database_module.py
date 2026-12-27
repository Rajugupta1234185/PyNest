import os

from pynest import Module, SQLAlchemyModule, get_sqlalchemy_session_factory_token


DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "sqlite:///./app.db",
)
SESSION_FACTORY = get_sqlalchemy_session_factory_token()
_sqlalchemy = SQLAlchemyModule.for_root(url=DATABASE_URL)


@Module(
    imports=(_sqlalchemy,),
    exports=(SESSION_FACTORY,),
)
class DatabaseModule:
    """Configure SQLAlchemy once and expose its shared session factory."""
