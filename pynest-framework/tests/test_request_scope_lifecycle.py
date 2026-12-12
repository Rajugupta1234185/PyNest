
import pytest

from pynest.core.container import Container
from pynest.core.resolution_context import ResolutionContext
from pynest.decorators.injectable import Injectable


events = []


@Injectable(scope="request")
class DatabaseService:

    async def on_init(self):
        events.append("database_init")

    async def on_destroy(self):
        events.append("database_destroy")


@Injectable(scope="request")
class UserService:

    def __init__(self, database: DatabaseService):
        self.database = database

    async def on_init(self):
        events.append("user_init")

    async def on_destroy(self):
        events.append("user_destroy")


@pytest.fixture(autouse=True)
def reset_events():
    events.clear()


@pytest.mark.asyncio
async def test_request_scope_initializes_instances_once():

    container = Container()

    container.register(DatabaseService)
    container.register(UserService)

    context = ResolutionContext()

    first = await container.resolve_async(UserService, context)
    second = await container.resolve_async(UserService, context)

    assert first is second

    assert events == [
        "database_init",
        "user_init",
    ]

    await context.close()


@pytest.mark.asyncio
async def test_request_scope_destroys_instances_on_close():

    container = Container()

    container.register(DatabaseService)
    container.register(UserService)

    context = ResolutionContext()

    await container.resolve_async(UserService, context)

    await context.close()

    assert events == [
        "database_init",
        "user_init",
        "user_destroy",
        "database_destroy",
    ]


@pytest.mark.asyncio
async def test_request_scope_destroys_instances_only_once():

    container = Container()

    container.register(DatabaseService)
    container.register(UserService)

    context = ResolutionContext()

    await container.resolve_async(UserService, context)

    await context.close()
    await context.close()

    assert events.count("user_destroy") == 1
    assert events.count("database_destroy") == 1


@pytest.mark.asyncio
async def test_different_contexts_have_independent_lifecycles():

    container = Container()

    container.register(DatabaseService)
    container.register(UserService)

    first_context = ResolutionContext()
    second_context = ResolutionContext()

    first = await container.resolve_async(
        UserService,
        first_context,
    )

    second = await container.resolve_async(
        UserService,
        second_context,
    )

    assert first is not second
    assert first.database is not second.database

    await first_context.close()
    await second_context.close()

    assert events.count("database_init") == 2
    assert events.count("user_init") == 2
    assert events.count("database_destroy") == 2
    assert events.count("user_destroy") == 2
