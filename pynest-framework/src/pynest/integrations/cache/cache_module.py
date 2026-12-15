from pynest.decorators.module import (
    DynamicModule,
    Module,
    Provider,
)

from pynest.integrations.redis import get_redis_client_token

from pynest.integrations.cache.cache_options import CacheOptions
from pynest.integrations.cache.cache_service import CacheService


@Module()
class CacheModule:

    @classmethod
    def for_root(
        cls,
        *,
        redis_name: str = "default",
        prefix: str = "pynest:cache",
        imports: tuple = (),
        is_global: bool = False,
    ) -> DynamicModule:

        options = CacheOptions(
            redis_name=redis_name,
            prefix=prefix,
            is_global=is_global,
        )

        cls._validate_options(options, imports)

        redis_token = get_redis_client_token(options.redis_name)

        def create_cache_service(redis_client):
            return CacheService(
                client=redis_client,
                prefix=options.prefix,
            )

        return DynamicModule(
            module=cls,
            imports=imports,
            providers=(
                Provider(
                    provide=CacheService,
                    use_factory=create_cache_service,
                    inject=(redis_token,),
                ),
            ),
            exports=(CacheService,),
            global_module=options.is_global,
        )

    @staticmethod
    def _validate_options(
        options: CacheOptions,
        imports: tuple,
    ) -> None:

        if not isinstance(options.redis_name, str) or not options.redis_name.strip():
            raise ValueError("Redis connection name must be a non-empty string.")

        if not isinstance(options.prefix, str) or not options.prefix.strip():
            raise ValueError("Cache prefix must be a non-empty string.")

        if not isinstance(options.is_global, bool):
            raise TypeError("is_global must be a boolean.")

        if not isinstance(imports, tuple):
            raise TypeError("imports must be a tuple.")