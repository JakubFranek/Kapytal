import locale

import pytest


def set_locale(name: str) -> None:
    """Sets the locale for one test, or skips the test if it is not installed. The
    _locale fixture sets it back before the next test."""

    for suffix in ("", ".UTF-8", ".utf8"):  # the names differ between systems
        try:
            locale.setlocale(locale.LC_ALL, name + suffix)
        except locale.Error:
            continue
        return
    pytest.skip(f"Locale {name} is not installed")
