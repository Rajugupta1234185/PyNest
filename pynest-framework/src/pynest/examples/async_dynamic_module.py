
from dataclasses import dataclass

from pynest.decorators.module import (
    DynamicModule,
    Module,
    Provider,
)


DATABASE_OPTIONS = "DATABASE_OPTIONS"


@dataclass
class DatabaseOptions:
    url: str
    pool_size: int = 10


class Environment:
    def __init__(self):
        self.database_url = "postgresql://localhost/chatflow"


@Module(
    providers=(Environment,),
    exports=(Environment,),
)
class ConfigModule:
    pass


class Database:
    def __init__(self, options: DatabaseOptions):
        self.options = options
        self.initialized = False

    async def on_init(self):
        self.initialized = True

    async def on_destroy(self):
        self.initialized = False


async def create_database(options: DatabaseOptions):
    return Database(options)


@Module()
class DatabaseModule:

    @classmethod
    def for_root_async(
        cls,
        *,
        use_factory,
        inject=(),
        imports=(),
    ):
        return DynamicModule(
            module=cls,
            imports=tuple(imports),
            providers=(
                Provider(
                    provide=DATABASE_OPTIONS,
                    use_factory=use_factory,
                    inject=tuple(inject),
                ),
                Provider(
                    provide=Database,
                    use_factory=create_database,
                    inject=(DATABASE_OPTIONS,),
                ),
            ),
            exports=(Database,),
        )


async def create_database_options(
    environment: Environment,
):
    return DatabaseOptions(
        url=environment.database_url,
        pool_size=20,
    )
