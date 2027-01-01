import pytest
from src.utilities.not_none import not_none


@pytest.mark.parametrize("value", [0, "", [], False])
def test_not_none(value: object) -> None:
    """Only None is refused, not other values which are false."""

    assert not_none(value) is value


def test_not_none_raises() -> None:
    """A missing value is reported where it is read, not somewhere later."""

    with pytest.raises(ValueError, match="received None"):
        not_none(None)
