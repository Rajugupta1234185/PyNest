from pynest import Module, Provider, get_sqlalchemy_session_factory_token
from auth.auth_controller import AuthController
from auth.auth_repository import AuthRepository
from auth.auth_service import AuthService
from database.database_module import DatabaseModule


@Module(
    imports=(DatabaseModule,),
    controllers=(AuthController,),
    providers=(
        Provider(
            provide=AuthRepository,
            use_factory=lambda sessions: AuthRepository(sessions),
            inject=(get_sqlalchemy_session_factory_token(),),
        ),
        Provider(
            provide=AuthService,
            use_factory=lambda repository: AuthService(repository),
            inject=(AuthRepository,),
        ),
    ),
    exports=(AuthRepository,),
)
class AuthModule:
    pass
