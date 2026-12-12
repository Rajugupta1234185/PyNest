from pynest.core.container import Container
from pynest.decorators.injectable import Injectable
from abc import ABC, abstractmethod
from pynest.core.exceptions import CircularDependencyException


from fastapi.testclient import TestClient

from pynest import  create_fastapi_app
import pytest

@Injectable()
class UserRepository:
    def find_all(self):
        return ["Raju", "Alex"]


@Injectable()
class UserService:

    def __init__(self, repo: UserRepository):
        self.repo = repo

    def find_all(self):
        return self.repo.find_all()


@Injectable(scope="transient")
class EmailService:
    pass


def test_constructor_injection():

    container = Container()

    container.register(UserRepository)
    container.register(UserService)

    service = container.resolve(UserService)

    assert service.find_all() == ["Raju", "Alex"]


def test_singleton_scope():

    container = Container()
    container.register(UserRepository)

    first = container.resolve(UserRepository)
    second = container.resolve(UserRepository)

    assert first is second


def test_transient_scope():

    container = Container()
    container.register(EmailService)

    first = container.resolve(EmailService)
    second = container.resolve(EmailService)

    assert first is not second




class IUserRepository(ABC):
    @abstractmethod
    def find_all(self):
        pass


class PostgreSQLUserRepository(IUserRepository):
    def find_all(self):
        return ["PostgreSQL users"]


class MongoUserRepository(IUserRepository):
    def find_all(self):
        return ["MongoDB users"]


@Injectable()
class InterfaceUserService:
    def __init__(self, repo: IUserRepository):
        self.repo = repo

    def get_users(self):
        return self.repo.find_all()


def test_interface_based_injection():
    container = Container()

    container.register(
        IUserRepository,
        implementation=PostgreSQLUserRepository,
    )
    container.register(InterfaceUserService)

    service = container.resolve(InterfaceUserService)

    assert service.get_users() == ["PostgreSQL users"]


def test_switch_implementation():
    container = Container()

    container.register(
        IUserRepository,
        implementation=MongoUserRepository,
    )
    container.register(InterfaceUserService)

    service = container.resolve(InterfaceUserService)

    assert service.get_users() == ["MongoDB users"]



#circular dependency check
@Injectable()
class ServiceA:
    def __init__(self, service_b: "ServiceB"):
        self.service_b = service_b


@Injectable()
class ServiceB:
    def __init__(self, service_a: ServiceA):
        self.service_a = service_a


def test_circular_dependency_detection():
    container = Container()

    container.register(ServiceA)
    container.register(ServiceB)

    with pytest.raises(CircularDependencyException):
        container.resolve(ServiceA)

#database --test
class Database:
    def __init__(self, url):
        self.url = url

class DatabaseConfig:
    def __init__(self):
        self.url = "postgresql://localhost/chatflow"


def create_database_with_config(config: DatabaseConfig):
    return Database(config.url)


def test_factory_dependency_injection():
    container = Container()

    container.register(DatabaseConfig)

    container.register_factory(
        Database,
        factory=create_database_with_config,
        inject=(DatabaseConfig,),
    )

    database = container.resolve(Database)

    assert database.url == "postgresql://localhost/chatflow"

def create_database():
    return Database("postgresql://localhost/chatflow")

class AsyncDatabase:
    def __init__(self, connected: bool):
        self.connected = connected


async def create_async_database():
    return AsyncDatabase(connected=True)


@pytest.mark.anyio
async def test_async_factory_provider():
    container = Container()

    container.register_factory(
        AsyncDatabase,
        factory=create_async_database,
    )

    database = await container.resolve_async(AsyncDatabase)

    assert isinstance(database, AsyncDatabase)
    assert database.connected is True


@pytest.mark.anyio
async def test_sync_factory_with_async_resolver():
    container = Container()

    container.register_factory(
        Database,
        factory=create_database,
    )

    database = await container.resolve_async(Database)

    assert database.url == "postgresql://localhost/chatflow"


async def create_async_database_with_config(config: DatabaseConfig):
    return AsyncDatabase(connected=bool(config.url))


@pytest.mark.anyio
async def test_async_factory_dependency_injection():
    container = Container()

    container.register(DatabaseConfig)

    container.register_factory(
        AsyncDatabase,
        factory=create_async_database_with_config,
        inject=(DatabaseConfig,),
    )

    database = await container.resolve_async(AsyncDatabase)

    assert database.connected is True

async def create_async_database_with_config(config: DatabaseConfig):
    return AsyncDatabase(connected=bool(config.url))


@pytest.mark.anyio
async def test_async_factory_dependency_injection():
    container = Container()

    container.register(DatabaseConfig)

    container.register_factory(
        AsyncDatabase,
        factory=create_async_database_with_config,
        inject=(DatabaseConfig,),
    )

    database = await container.resolve_async(AsyncDatabase)

    assert database.connected is True


class LifecycleService:

    def __init__(self):
        self.initialized = False
        self.destroyed = False

    def on_init(self):
        self.initialized = True

    def on_destroy(self):
        self.destroyed = True


@pytest.mark.anyio
async def test_provider_lifecycle():

    container = Container()

    container.register(LifecycleService)

    service = container.resolve(LifecycleService)

    await container.initialize()

    assert service.initialized is True

    await container.shutdown()

    assert service.destroyed is True



class AsyncLifecycleService:

    def __init__(self):
        self.initialized = False
        self.destroyed = False

    async def on_init(self):
        self.initialized = True

    async def on_destroy(self):
        self.destroyed = True


@pytest.mark.anyio
async def test_async_provider_lifecycle():

    container = Container()

    container.register(AsyncLifecycleService)

    service = await container.resolve_async(
        AsyncLifecycleService
    )

    await container.initialize()

    assert service.initialized is True

    await container.shutdown()

    assert service.destroyed is True


lifecycle_events = []


class FirstService:

    def on_init(self):
        lifecycle_events.append("first_init")

    def on_destroy(self):
        lifecycle_events.append("first_destroy")


class SecondService:

    def on_init(self):
        lifecycle_events.append("second_init")

    def on_destroy(self):
        lifecycle_events.append("second_destroy")


@pytest.mark.anyio
async def test_lifecycle_execution_order():

    lifecycle_events.clear()

    container = Container()

    container.register(FirstService)
    container.register(SecondService)

    container.resolve(FirstService)
    container.resolve(SecondService)

    await container.initialize()
    await container.shutdown()

    assert lifecycle_events == [
        "first_init",
        "second_init",
        "second_destroy",
        "first_destroy",
    ]



@Injectable()
class ApplicationService:

    def __init__(self):
        self.initialized = False
        self.destroyed = False

    async def on_init(self):
        self.initialized = True

    async def on_destroy(self):
        self.destroyed = True


def test_fastapi_lifecycle_integration():

    container = Container()

    container.register(ApplicationService)

    # Resolve the provider before application startup
    service = container.resolve(ApplicationService)

    app = create_fastapi_app(
        container,
        title="PyNest Application",
        version="0.1.0",
    )

    @app.get("/health")
    def health_check():
        return {"status": "healthy"}

    with TestClient(app) as client:

        # Startup hook executed
        assert service.initialized is True

        response = client.get("/health")

        assert response.status_code == 200
        assert response.json() == {"status": "healthy"}

        assert app.state.container is container

    # Shutdown hook executed
    assert service.destroyed is True