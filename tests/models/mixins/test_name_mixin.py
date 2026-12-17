import pytest
from src.models.custom_exceptions import InvalidCharacterError
from src.models.mixins.name_mixin import NameMixin


class ConcreteNameMixin(NameMixin):
    __slots__ = ("_allow_colon", "_allow_slash", "_name")
    ALLOW_SLASH = True
    _name: str


def test_colon() -> None:
    with pytest.raises(
        InvalidCharacterError, match=r"Colons in ConcreteNameMixin.name are forbidden"
    ):
        ConcreteNameMixin(name=":")
