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

    def __init__(self):
        self._lock = asyncio.Lock()
        self._fixed_windows = {}
        self._sliding_windows = defaultdict(deque)

    async def consume_many(
        self,
        key: str,
        policies: list[dict],
    ) -> list[RateLimitResult]:

        if not policies:
            raise ValueError("At least one rate-limit policy is required.")

        now = time.monotonic()

        async with self._lock:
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
                    requests = self._sliding_windows[storage_key]
                    cutoff = now - ttl

                    while requests and requests[0] <= cutoff:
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

                    else:
                        requests = self._sliding_windows[
                            evaluation["key"]
                        ]
                        requests.append(now)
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

            return results

    async def clear(self) -> None:
        async with self._lock:
            self._fixed_windows.clear()
            self._sliding_windows.clear()