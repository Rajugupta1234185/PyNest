
import json
from datetime import timedelta
from typing import Any
import secrets
from dataclasses import dataclass


@dataclass(frozen=True)
class CacheLockLease:
    token: str
    fencing_token: int


class CacheService:
    """
    Redis-backed cache service.

    Values are JSON serialized.
    All keys are isolated under the configured prefix.
    """

    def __init__(self, client: Any, prefix: str = "pynest:cache"):
        if not isinstance(prefix, str) or not prefix.strip():
            raise ValueError("Cache prefix must be a non-empty string.")

        self.client = client
        self.prefix = prefix.strip().strip(":")

        if not self.prefix:
            raise ValueError("Cache prefix must contain non-colon characters.")

    def _build_key(self, key: str) -> str:
        if not isinstance(key, str) or not key.strip():
            raise ValueError("Cache key must be a non-empty string.")

        return f"{self.prefix}:{key.strip()}"

    def _build_pattern(self, pattern: str) -> str:
        if not isinstance(pattern, str) or not pattern.strip():
            raise ValueError("Cache pattern must be a non-empty string.")

        return f"{self.prefix}:{pattern.strip().lstrip(':')}"

    @staticmethod
    def _validate_ttl(ttl: int | timedelta | None):
        if ttl is None:
            return None

        if isinstance(ttl, bool):
            raise TypeError("TTL must be a positive integer or timedelta.")

        if isinstance(ttl, int):
            if ttl <= 0:
                raise ValueError("TTL must be greater than zero.")
            return ttl

        if isinstance(ttl, timedelta):
            if ttl.total_seconds() <= 0:
                raise ValueError("TTL must be greater than zero.")
            return ttl

        raise TypeError("TTL must be a positive integer or timedelta.")

    async def get(self, key: str) -> Any | None:
        redis_key = self._build_key(key)
        value = await self.client.get(redis_key)

        if value is None:
            return None

        return json.loads(value)

    async def set(
        self,
        key: str,
        value: Any,
        ttl: int | timedelta | None = None,
    ) -> bool:
        redis_key = self._build_key(key)
        validated_ttl = self._validate_ttl(ttl)

        serialized = json.dumps(
            value,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )

        result = await self.client.set(
            redis_key,
            serialized,
            ex=validated_ttl,
        )

        return bool(result)

    async def delete(self, key: str) -> bool:
        redis_key = self._build_key(key)
        deleted = await self.client.delete(redis_key)
        return deleted > 0

    async def exists(self, key: str) -> bool:
        redis_key = self._build_key(key)
        return bool(await self.client.exists(redis_key))

    async def delete_pattern(self, pattern: str) -> int:
        """
        Delete keys matching a Redis glob pattern within this cache prefix.

        Example:
            await cache.delete_pattern("http:users:*")

        This never scans or deletes keys outside the configured prefix.
        """
        redis_pattern = self._build_pattern(pattern)
        batch = []
        deleted_count = 0
        batch_size = 500

        async for key in self.client.scan_iter(match=redis_pattern):
            batch.append(key)

            if len(batch) >= batch_size:
                deleted_count += await self.client.delete(*batch)
                batch.clear()

        if batch:
            deleted_count += await self.client.delete(*batch)

        return deleted_count

    async def clear(self) -> int:
        """
        Delete all keys belonging to this cache prefix.
        Does not flush the Redis database.
        """
        return await self.delete_pattern("*")

    
    async def acquire_lock(
        self,
        key: str,
        *,
        timeout: int = 30,
    ) -> str | None:
        """
        Atomically acquire a distributed Redis lock.

        Returns the unique ownership token when acquired.
        Returns None when another instance owns the lock.
        """
        if isinstance(timeout, bool) or not isinstance(timeout, int):
            raise TypeError("Lock timeout must be a positive integer.")

        if timeout <= 0:
            raise ValueError("Lock timeout must be greater than zero.")

        redis_key = self._build_key(f"lock:{key}")
        token = secrets.token_urlsafe(32)

        result = await self.client.set(
            redis_key,
            token,
            nx=True,
            ex=timeout,
        )

        return token if result else None

    async def release_lock(
        self,
        key: str,
        token: str,
    ) -> bool:
        """
        Release a lock only when the supplied token owns it.

        Compare-and-delete is atomic, preventing an expired lock
        owner from deleting a lock acquired by another instance.
        """
        if not isinstance(token, str) or not token:
            raise ValueError("Lock token must be a non-empty string.")

        redis_key = self._build_key(f"lock:{key}")

        script = """
        if redis.call("GET", KEYS[1]) == ARGV[1] then
            return redis.call("DEL", KEYS[1])
        else
            return 0
        end
        """

        result = await self.client.eval(
            script,
            1,
            redis_key,
            token,
        )

        return bool(result)


    async def acquire_lock_lease(
        self,
        key: str,
        *,
        timeout: int = 30,
    ) -> CacheLockLease | None:
        """
        Acquire a distributed lock and obtain a monotonic fencing token.

        Both operations happen atomically inside Redis.
        """
        if isinstance(timeout, bool) or not isinstance(timeout, int):
            raise TypeError("Lock timeout must be a positive integer.")

        if timeout <= 0:
            raise ValueError("Lock timeout must be greater than zero.")

        lock_key = self._build_key(f"lock:{key}")
        fence_key = self._build_key(f"lock-fence:{key}")
        token = secrets.token_urlsafe(32)

        script = """
        if redis.call("EXISTS", KEYS[1]) == 1 then
            return nil
        end

        local fence = redis.call("INCR", KEYS[2])

        redis.call(
            "SET",
            KEYS[1],
            ARGV[1],
            "EX",
            ARGV[2]
        )

        return fence
        """

        fence = await self.client.eval(
            script,
            2,
            lock_key,
            fence_key,
            token,
            timeout,
        )

        if fence is None or fence == 0:
            return None

        return CacheLockLease(
            token=token,
            fencing_token=int(fence),
        )

    async def renew_lock_lease(
        self,
        key: str,
        lease: CacheLockLease,
        *,
        timeout: int = 30,
    ) -> bool:
        """Renew a lease only if its owner and fencing token still match."""
        if isinstance(timeout, bool) or not isinstance(timeout, int):
            raise TypeError("Lock timeout must be a positive integer.")

        if timeout <= 0:
            raise ValueError("Lock timeout must be greater than zero.")

        lock_key = self._build_key(f"lock:{key}")
        fence_key = self._build_key(f"lock-fence:{key}")

        script = """
        if redis.call("GET", KEYS[1]) ~= ARGV[1] then
            return 0
        end

        if redis.call("GET", KEYS[2]) ~= ARGV[2] then
            return 0
        end

        return redis.call("EXPIRE", KEYS[1], ARGV[3])
        """

        result = await self.client.eval(
            script,
            2,
            lock_key,
            fence_key,
            lease.token,
            str(lease.fencing_token),
            timeout,
        )

        return bool(result)

    async def release_lock_lease(
        self,
        key: str,
        lease: CacheLockLease,
    ) -> bool:
        """Release only the exact lock lease owned by this instance."""
        lock_key = self._build_key(f"lock:{key}")
        fence_key = self._build_key(f"lock-fence:{key}")

        script = """
        if redis.call("GET", KEYS[1]) ~= ARGV[1] then
            return 0
        end

        if redis.call("GET", KEYS[2]) ~= ARGV[2] then
            return 0
        end

        return redis.call("DEL", KEYS[1])
        """

        result = await self.client.eval(
            script,
            2,
            lock_key,
            fence_key,
            lease.token,
            str(lease.fencing_token),
        )

        return bool(result)

    async def set_if_lock_owner(
        self,
        key: str,
        value: Any,
        lease: CacheLockLease,
        ttl: int | timedelta | None = None,
    ) -> bool:
        """
        Store a cache result only while this lease is still current.

        Redis verifies both ownership and fencing token atomically.
        """
        validated_ttl = self._validate_ttl(ttl)

        serialized = json.dumps(
            value,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )

        lock_key = self._build_key(f"lock:{key}")
        fence_key = self._build_key(f"lock-fence:{key}")
        cache_key = self._build_key(key)

        ttl_ms = ""

        if isinstance(validated_ttl, int):
            ttl_ms = str(validated_ttl * 1000)
        elif isinstance(validated_ttl, timedelta):
            ttl_ms = str(
                max(1, int(validated_ttl.total_seconds() * 1000))
            )

        script = """
        if redis.call("GET", KEYS[1]) ~= ARGV[1] then
            return 0
        end

        if redis.call("GET", KEYS[2]) ~= ARGV[2] then
            return 0
        end

        if ARGV[4] == "" then
            redis.call("SET", KEYS[3], ARGV[3])
        else
            redis.call(
                "SET",
                KEYS[3],
                ARGV[3],
                "PX",
                ARGV[4]
            )
        end

        return 1
        """

        result = await self.client.eval(
            script,
            3,
            lock_key,
            fence_key,
            cache_key,
            lease.token,
            str(lease.fencing_token),
            serialized,
            ttl_ms,
        )

        return bool(result)
