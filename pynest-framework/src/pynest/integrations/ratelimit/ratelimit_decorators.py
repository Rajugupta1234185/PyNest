def _set_metadata(target, key: str, value) -> None:
    metadata = dict(getattr(target, "__pynest_metadata__", {}))
    metadata[key] = value
    target.__pynest_metadata__ = metadata


def _validate_policy(limit: int, ttl: int, name: str) -> None:
    if (
        isinstance(limit, bool)
        or not isinstance(limit, int)
        or limit <= 0
    ):
        raise ValueError("Throttle limit must be a positive integer.")

    if (
        isinstance(ttl, bool)
        or not isinstance(ttl, int)
        or ttl <= 0
    ):
        raise ValueError("Throttle TTL must be a positive integer.")

    if not isinstance(name, str) or not name.strip():
        raise ValueError("Throttle policy name must be non-empty.")


def Throttle(
    *,
    limit: int,
    ttl: int,
    name: str | None = None,
    strategy: str | None = None,
):
    """
    Add an independent rate-limit policy.

    Multiple Throttle decorators can be stacked.
    """

    policy_name = name or f"limit-{limit}-ttl-{ttl}"

    _validate_policy(limit, ttl, policy_name)

    if strategy is not None and strategy not in {"fixed", "sliding"}:
        raise ValueError("Strategy must be 'fixed' or 'sliding'.")

    policy = {
        "name": policy_name,
        "limit": limit,
        "ttl": ttl,
    }

    if strategy is not None:
        policy["strategy"] = strategy

    def decorator(target):
        metadata = dict(
            getattr(target, "__pynest_metadata__", {})
        )

        existing = list(
            metadata.get("ratelimit_policies", ())
        )

        existing = [
            item
            for item in existing
            if item["name"] != policy_name
        ]

        existing.append(policy)

        metadata["ratelimit_policies"] = tuple(existing)
        target.__pynest_metadata__ = metadata

        return target

    return decorator


def SkipThrottle():
    """Skip rate limiting on a controller or handler."""

    def decorator(target):
        _set_metadata(target, "ratelimit_skip", True)
        return target

    return decorator