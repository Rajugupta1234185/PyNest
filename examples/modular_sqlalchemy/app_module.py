from pynest import Module
from auth.auth_module import AuthModule
from users.users_module import UsersModule


@Module(imports=(UsersModule, AuthModule))
class AppModule:
    pass
