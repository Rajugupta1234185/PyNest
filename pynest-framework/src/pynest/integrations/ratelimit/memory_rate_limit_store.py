import asyncio
import time
from collections import defaultdict, deque

from .ratelimit_result import RateLimitResult
from .ratelimit_store import RateLimitStore


class MemoryRateLimitStore(RateLimitStore):
    """
    Process-local atomic multi-policy rate-limit storage.

    All policies for one request are evaluated under one asyncio lock.
    Counters are updated only if every policy allows the request.
    """

    def __init__(self, *, max_entries: int = 100_000):
        if isinstance(max_entries, bool) or not isinstance(max_entries, int) or max_entries < 1:
            raise ValueError("max_entries must be a positive integer.")
        self._lock = asyncio.Lock()
        self._fixed_windows = {}
        self._sliding_windows = defaultdict(deque)
        self._expirations = {}
        self._max_entries = max_entries

    async def consume_many(
        self,
        key: str,
        policies: list[dict],
    ) -> list[RateLimitResult]:

        if not policies:
            raise ValueError("At least one rate-limit policy is required.")

        now = time.monotonic()

        async with self._lock:
            # Expire untouched keys too, so quiet clients do not leave stale
            # entries behind indefinitely.
            for storage_key, expires_at in tuple(self._expirations.items()):
                if now >= expires_at:
                    self._fixed_windows.pop(storage_key, None)
                    self._sliding_windows.pop(storage_key, None)
                    self._expirations.pop(storage_key, None)

            evaluations = []
            all_allowed = True

            for policy in policies:
                name = policy["name"]
                limit = policy["limit"]
                ttl = policy["ttl"]
                strategy = policy["strategy"]

                storage_key = f"{key}:{name}"

                if strategy == "fixed":
                    window = self._fixed_windows.get(storage_key)

                    if window is None:
                        window_start = now
                        count = 0
                    else:
                        window_start, count = window

                        if now - window_start >= ttl:
                            window_start = now
                            count = 0

                    retry_after = max(
                        0.0,
                        ttl - (now - window_start),
                    )

                    allowed = count < limit

                    evaluations.append({
                        "key": storage_key,
                        "strategy": strategy,
                        "limit": limit,
                        "ttl": ttl,
                        "window_start": window_start,
                        "count": count,
                        "retry_after": retry_after,
                        "allowed": allowed,
                    })

                elif strategy == "sliding":
                    requests = self._sliding_windows.get(storage_key, ())
                    cutoff = now - ttl

                    while isinstance(requests, deque) and requests and requests[0] <= cutoff:
                        requests.popleft()

                    count = len(requests)

                    retry_after = (
                        max(0.0, requests[0] + ttl - now)
                        if requests
                        else float(ttl)
                    )

                    allowed = count < limit

                    evaluations.append({
                        "key": storage_key,
                        "strategy": strategy,
                        "limit": limit,
                        "ttl": ttl,
                        "count": count,
                        "retry_after": retry_after,
                        "allowed": allowed,
                    })

                else:
                    raise ValueError(
                        f"Unsupported rate-limit strategy: {strategy}"
                    )

                if not allowed:
                    all_allowed = False

            results = []

            for evaluation in evaluations:
                count = evaluation["count"]
                allowed = evaluation["allowed"]

                if all_allowed:
                    if evaluation["strategy"] == "fixed":
                        count += 1

                        self._fixed_windows[evaluation["key"]] = (
                            evaluation["window_start"],
                            count,
                        )
                        self._expirations[evaluation["key"]] = (
                            evaluation["window_start"] + evaluation["ttl"]
                        )

                    else:
                        requests = self._sliding_windows.setdefault(
                            evaluation["key"], deque()
                        )
                        requests.append(now)
                        self._expirations[evaluation["key"]] = now + evaluation["ttl"]
                        count += 1

                        retry_after = max(
                            0.0,
                            requests[0] + evaluation["ttl"] - now,
                        )

                        evaluation["retry_after"] = retry_after

                results.append(
                    RateLimitResult(
                        allowed=allowed,
                        limit=evaluation["limit"],
                        current=count,
                        remaining=max(
                            0,
                            evaluation["limit"] - count,
                        ),
                        retry_after=evaluation["retry_after"],
                    )
                )

            # Bound memory under high-cardinality client identifiers. Expiry
            # cleanup above preserves active windows; oldest inserted entries
            # are evicted only when the configured safety ceiling is reached.
            while len(self._fixed_windows) + len(self._sliding_windows) > self._max_entries:
                if self._fixed_windows:
                    key_to_remove = next(iter(self._fixed_windows))
                    self._fixed_windows.pop(key_to_remove)
                    self._expirations.pop(key_to_remove, None)
                elif self._sliding_windows:
                    key_to_remove = next(iter(self._sliding_windows))
                    self._sliding_windows.pop(key_to_remove)
                    self._expirations.pop(key_to_remove, None)

            return results

    async def clear(self) -> None:
        async with self._lock:
            self._fixed_windows.clear()
            self._sliding_windows.clear()
            self._expirations.clear()
