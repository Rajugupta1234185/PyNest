
import asyncio
import hashlib
import json
import time

from starlette.responses import Response

from pynest.core.interceptor import Interceptor
from pynest.integrations.cache import CacheService

from pynest.decorators.cache_ttl import CACHE_TTL_METADATA_KEY
from pynest.decorators.cache_key import CACHE_KEY_METADATA_KEY
from pynest.decorators.cache_evict import CACHE_EVICT_METADATA_KEY
from pynest.decorators.cache_put import CACHE_PUT_METADATA_KEY
from pynest.decorators.cache_lock import CACHE_LOCK_METADATA_KEY


class CacheInterceptor(Interceptor):
    """
    Redis-backed HTTP response cache with distributed stampede protection.

    Supports renewable lock leases and fencing-protected cache writes.
    """

    def __init__(self, cache_service: CacheService):
        self.cache_service = cache_service

    @staticmethod
    def _build_cache_key(context, request) -> str:
        controller = context.get_class()
        handler = context.get_handler()

        namespace = context.get_metadata(
            CACHE_KEY_METADATA_KEY,
            "default",
        )

        identity = {
            "namespace": namespace,
            "controller": (
                f"{controller.__module__}.{controller.__qualname__}"
            ),
            "handler": handler.__name__,
            "method": request.method.upper(),
            "path": request.url.path,
            "query": sorted(request.query_params.multi_items()),
            "headers": {
                name: request.headers.get(name, "")
                for name in (
                    "authorization",
                    "cookie",
                    "accept",
                    "accept-language",
                )
            },
        }

        serialized = json.dumps(
            identity,
            sort_keys=True,
            separators=(",", ":"),
        )

        fingerprint = hashlib.sha256(
            serialized.encode("utf-8")
        ).hexdigest()

        return f"http:{namespace}:{fingerprint}"

    async def _get_cached(self, cache_key):
        try:
            cached = await self.cache_service.get(cache_key)

            if (
                isinstance(cached, dict)
                and cached.get("_pynest_cache_entry") is True
                and "value" in cached
            ):
                return True, cached["value"]

        except Exception:
            pass

        return False, None

    async def _store_cached(self, cache_key, result, ttl):
        if isinstance(result, Response):
            return

        try:
            await self.cache_service.set(
                cache_key,
                {
                    "_pynest_cache_entry": True,
                    "value": result,
                },
                ttl=ttl,
            )
        except Exception:
            pass

    async def _renew_lease(
        self,
        cache_key,
        lease,
        lock_timeout,
        interval,
        stop_event,
    ):
        while not stop_event.is_set():
            try:
                await asyncio.wait_for(
                    stop_event.wait(),
                    timeout=interval,
                )
                return
            except asyncio.TimeoutError:
                pass

            try:
                renewed = await self.cache_service.renew_lock_lease(
                    cache_key,
                    lease,
                    timeout=lock_timeout,
                )
            except Exception:
                return

            if not renewed:
                return

    async def _execute_with_lock(
        self,
        cache_key,
        ttl,
        lock_options,
        next_handler,
        force_refresh=False,
    ):
        lock_timeout = lock_options["lock_timeout"]
        wait_timeout = lock_options["wait_timeout"]
        poll_interval = lock_options["poll_interval"]

        if not force_refresh:
            found, value = await self._get_cached(cache_key)

            if found:
                return value

        try:
            lease = await self.cache_service.acquire_lock_lease(
                cache_key,
                timeout=lock_timeout,
            )
        except Exception:
            # Redis unavailable: preserve application availability.
            return await next_handler()

        if lease is None:
            deadline = time.monotonic() + wait_timeout

            while time.monotonic() < deadline:
                await asyncio.sleep(poll_interval)

                found, value = await self._get_cached(cache_key)

                if found:
                    return value

                try:
                    lease = await self.cache_service.acquire_lock_lease(
                        cache_key,
                        timeout=lock_timeout,
                    )
                except Exception:
                    return await next_handler()

                if lease is not None:
                    break

            if lease is None:
                # Avoid indefinite waiting. This request executes
                # without writing an unprotected cache result.
                return await next_handler()

        # Another instance may have populated the cache immediately
        # before this instance acquired the lock.
        if not force_refresh:
            found, value = await self._get_cached(cache_key)

            if found:
                try:
                    await self.cache_service.release_lock_lease(
                        cache_key,
                        lease,
                    )
                except Exception:
                    pass

                return value

        stop_event = asyncio.Event()
        renewal_interval = max(0.05, lock_timeout / 3)

        renewal_task = asyncio.create_task(
            self._renew_lease(
                cache_key=cache_key,
                lease=lease,
                lock_timeout=lock_timeout,
                interval=renewal_interval,
                stop_event=stop_event,
            )
        )

        try:
            result = await next_handler()

            if not isinstance(result, Response):
                try:
                    await self.cache_service.set_if_lock_owner(
                        cache_key,
                        {
                            "_pynest_cache_entry": True,
                            "value": result,
                        },
                        lease,
                        ttl=ttl,
                    )
                except Exception:
                    pass

            return result

        finally:
            stop_event.set()
            renewal_task.cancel()

            try:
                await renewal_task
            except asyncio.CancelledError:
                pass

            try:
                await self.cache_service.release_lock_lease(
                    cache_key,
                    lease,
                )
            except Exception:
                pass

    async def _evict_namespaces(self, namespaces):
        for namespace in namespaces:
            await self.cache_service.delete_pattern(
                f"http:{namespace}:*"
            )

    async def intercept(self, context, next_handler):
        request = context.switch_to_http().get_request()

        if request is None:
            return await next_handler()

        method = request.method.upper()

        if method != "GET":
            result = await next_handler()

            namespaces = context.get_metadata(
                CACHE_EVICT_METADATA_KEY,
                (),
            )

            if (
                namespaces
                and not (
                    isinstance(result, Response)
                    and result.status_code >= 400
                )
            ):
                try:
                    await self._evict_namespaces(namespaces)
                except Exception:
                    pass

            return result

        ttl = context.get_metadata(CACHE_TTL_METADATA_KEY)

        if ttl is None:
            return await next_handler()

        cache_key = self._build_cache_key(context, request)

        force_refresh = bool(
            context.get_metadata(CACHE_PUT_METADATA_KEY, False)
        )

        lock_options = context.get_metadata(
            CACHE_LOCK_METADATA_KEY
        )

        if lock_options:
            return await self._execute_with_lock(
                cache_key=cache_key,
                ttl=ttl,
                lock_options=lock_options,
                next_handler=next_handler,
                force_refresh=force_refresh,
            )

        if not force_refresh:
            found, value = await self._get_cached(cache_key)

            if found:
                return value

        result = await next_handler()

        await self._store_cached(cache_key, result, ttl)

        return result
