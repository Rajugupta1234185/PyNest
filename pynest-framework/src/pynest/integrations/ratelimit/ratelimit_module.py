
from pynest.decorators.module import DynamicModule, Module, Provider
from pynest.integrations.redis import get_redis_client_token

from .memory_rate_limit_store import MemoryRateLimitStore
from .ratelimit_guard import RateLimitGuard
from .ratelimit_options import RateLimitOptions
from .ratelimit_service import RateLimitService
from .ratelimit_store import RateLimitStore
from .redis_rate_limit_store import RedisRateLimitStore


@Module()
class RateLimitModule:

    @classmethod
    def for_root(
        cls,
        *,
        limit: int = 100,
        ttl: int = 60,
        storage: str = "memory",
        strategy: str = "fixed",
        prefix: str = "pynest:ratelimit",
        redis_name: str = "default",
        key_func=None,
        client_identifier: str = "ip",
        imports=(),
        is_global: bool = False,
    ) -> DynamicModule:

        options = RateLimitOptions(
            limit=limit,
            ttl=ttl,
            storage=storage,
            strategy=strategy,
            prefix=prefix,
            redis_name=redis_name,
            key_func=key_func,
            client_identifier=client_identifier,
            is_global=is_global,
        )

        providers = [
            Provider(
                provide=RateLimitOptions,
                use_value=options,
            ),
        ]

        if options.storage == "memory":

            def create_memory_store():
                return MemoryRateLimitStore()

            providers.append(
                Provider(
                    provide=RateLimitStore,
                    use_factory=create_memory_store,
                )
            )

        else:
            redis_token = get_redis_client_token(options.redis_name)

            def create_redis_store(redis_client):
                return RedisRateLimitStore(
                    client=redis_client,
                    prefix=options.prefix,
                )

            providers.append(
                Provider(
                    provide=RateLimitStore,
                    use_factory=create_redis_store,
                    inject=(redis_token,),
                )
            )

        def create_rate_limit_service(store, rate_limit_options):
            return RateLimitService(
                store=store,
                options=rate_limit_options,
            )

        providers.append(
            Provider(
                provide=RateLimitService,
                use_factory=create_rate_limit_service,
                inject=(RateLimitStore, RateLimitOptions),
            )
        )

        def create_rate_limit_guard(service):
            return RateLimitGuard(service)

        providers.append(
            Provider(
                provide=RateLimitGuard,
                use_factory=create_rate_limit_guard,
                inject=(RateLimitService,),
            )
        )

        return DynamicModule(
            module=cls,
            imports=tuple(imports),
            providers=tuple(providers),
            exports=(
                RateLimitGuard,
                RateLimitService,
            ),
            global_module=options.is_global,
        )
