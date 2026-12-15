import secrets

from .ratelimit_result import RateLimitResult
from .ratelimit_store import RateLimitStore


_MULTI_POLICY_SCRIPT = """
local policy_count = #KEYS
local evaluations = {}
local all_allowed = true

-- Phase 1: Evaluate every policy without consuming quota.
for i = 1, policy_count do
    local key = KEYS[i]
    local arg_index = ((i - 1) * 4) + 1

    local strategy = ARGV[arg_index]
    local limit = tonumber(ARGV[arg_index + 1])
    local window_ms = tonumber(ARGV[arg_index + 2])

    local count = 0
    local retry_ms = window_ms

    if strategy == "fixed" then
        count = tonumber(redis.call("GET", key) or "0")

        local current_ttl = redis.call("PTTL", key)

        if current_ttl >= 0 then
            retry_ms = current_ttl
        end

    elseif strategy == "sliding" then
        local time = redis.call("TIME")
        local now = (tonumber(time[1]) * 1000)
                    + math.floor(tonumber(time[2]) / 1000)

        local cutoff = now - window_ms

        redis.call(
            "ZREMRANGEBYSCORE",
            key,
            "-inf",
            cutoff
        )

        count = redis.call("ZCARD", key)

        local oldest = redis.call(
            "ZRANGE",
            key,
            0,
            0,
            "WITHSCORES"
        )

        if oldest[2] then
            retry_ms = math.max(
                0,
                tonumber(oldest[2]) + window_ms - now
            )
        end
    else
        return redis.error_reply("Unsupported rate-limit strategy")
    end

    local allowed = 1

    if count >= limit then
        allowed = 0
        all_allowed = false
    end

    evaluations[i] = {
        count,
        retry_ms,
        allowed
    }
end

-- Phase 2: Consume all policies only if all policies allow.
if all_allowed then
    for i = 1, policy_count do
        local key = KEYS[i]
        local arg_index = ((i - 1) * 4) + 1

        local strategy = ARGV[arg_index]
        local window_ms = tonumber(ARGV[arg_index + 2])
        local member = ARGV[arg_index + 3]

        if strategy == "fixed" then
            local count = redis.call("INCR", key)

            if count == 1 then
                redis.call("PEXPIRE", key, window_ms)
            end

            evaluations[i][1] = count
            evaluations[i][2] = redis.call("PTTL", key)

        else
            local time = redis.call("TIME")
            local now = (tonumber(time[1]) * 1000)
                        + math.floor(tonumber(time[2]) / 1000)

            redis.call("ZADD", key, now, member)

            local count = redis.call("ZCARD", key)

            redis.call("PEXPIRE", key, window_ms)

            local oldest = redis.call(
                "ZRANGE",
                key,
                0,
                0,
                "WITHSCORES"
            )

            local retry_ms = 0

            if oldest[2] then
                retry_ms = math.max(
                    0,
                    tonumber(oldest[2]) + window_ms - now
                )
            end

            evaluations[i][1] = count
            evaluations[i][2] = retry_ms
        end
    end
end

-- Return count, retry time and individual policy status.
local output = {}

for i = 1, policy_count do
    table.insert(output, evaluations[i][1])
    table.insert(output, evaluations[i][2])
    table.insert(output, evaluations[i][3])
end

return output
"""


class RedisRateLimitStore(RateLimitStore):
    """
    Distributed rate-limit store.

    The Redis client lifecycle belongs to the RedisModule.
    All policies for one request are evaluated by one Lua operation.
    """

    def __init__(
        self,
        client,
        *,
        prefix: str = "pynest:ratelimit",
    ):
        if client is None:
            raise ValueError("Redis client is required.")

        if not isinstance(prefix, str) or not prefix.strip():
            raise ValueError("Redis prefix must be a non-empty string.")

        self._client = client
        self._prefix = prefix.rstrip(":")

    def _make_key(self, key: str, name: str) -> str:
        return f"{self._prefix}:{key}:{name}"

    async def consume_many(
        self,
        key: str,
        policies: list[dict],
    ) -> list[RateLimitResult]:

        if not policies:
            raise ValueError("At least one rate-limit policy is required.")

        keys = []
        arguments = []

        for policy in policies:
            keys.append(
                self._make_key(key, policy["name"])
            )

            arguments.extend([
                policy["strategy"],
                policy["limit"],
                policy["ttl"] * 1000,
                secrets.token_urlsafe(16),
            ])

        raw_result = await self._client.eval(
            _MULTI_POLICY_SCRIPT,
            len(keys),
            *keys,
            *arguments,
        )

        results = []

        for index, policy in enumerate(policies):
            offset = index * 3

            count = int(raw_result[offset])
            retry_ms = max(0, int(raw_result[offset + 1]))
            allowed = bool(int(raw_result[offset + 2]))

            results.append(
                RateLimitResult(
                    allowed=allowed,
                    limit=policy["limit"],
                    current=count,
                    remaining=max(0, policy["limit"] - count),
                    retry_after=retry_ms / 1000,
                )
            )

        return results