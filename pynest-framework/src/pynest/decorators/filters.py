def UseFilters(*filters: type):
    def decorator(target):
        existing_filters = list(
            getattr(target, "__pynest_filters__", [])
        )

        existing_filters.extend(filters)

        target.__pynest_filters__ = tuple(existing_filters)

        return target

    return decorator