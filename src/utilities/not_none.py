def not_none[T](value: T | None) -> T:
    """Returns the value, or raises an exception if it is None. Meant for values which
    always exist, but are declared as optional, for example most getters of Qt."""

    if value is None:
        raise ValueError("Expected a value, received None.")
    return value
