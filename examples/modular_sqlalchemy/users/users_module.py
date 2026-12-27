from pynest import Module, Provider, get_sqlalchemy_session_factory_token
from database.database_module import DatabaseModule
from users.users_controller import UsersController
from users.users_repository import UserRepository
from users.users_service import UsersService


@Module(
    imports=(DatabaseModule,),
    controllers=(UsersController,),
    providers=(
        Provider(
            provide=UserRepository,
            use_factory=lambda sessions: UserRepository(sessions),
            inject=(get_sqlalchemy_session_factory_token(),),
        ),
        Provider(
            provide=UsersService,
            use_factory=lambda repository: UsersService(repository),
            inject=(UserRepository,),
        ),
    ),
    exports=(UserRepository,),
)
class UsersModule:
    pass
