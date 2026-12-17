from abc import ABC, abstractmethod
from typing import ClassVar

from src.models.custom_exceptions import InvalidCharacterError


class NameLengthError(ValueError):
    """Raised when the length of 'name' string is incorrect."""


class NameMixin(ABC):
    __slots__ = ()

    NAME_MIN_LENGTH: ClassVar[int] = 1
    NAME_MAX_LENGTH: ClassVar[int] = 64
    ALLOW_SLASH: ClassVar[bool] = False
    # colons are always forbidden, as they are used for Attribute:Amount pairs
    # in JSON de/serialization
    # TODO: allow colons and solve this in a more elegant way?
    ALLOW_COLON: ClassVar[bool] = False

    def __init__(
        self,
        name: str,
        *args: object,
        **kwargs: object,
    ) -> None:
        super().__init__(*args, **kwargs)

        self.name = name

    @property
    def name(self) -> str:
        return self._name

    @name.setter
    def name(self, name: str) -> None:
        if not isinstance(name, str):
            raise TypeError(f"{self.__class__.__name__}.name must be a string.")

        if hasattr(self, "_name") and self._name == name:
            return

        if not (self.NAME_MIN_LENGTH <= len(name) <= self.NAME_MAX_LENGTH):
            raise NameLengthError(
                f"{self.__class__.__name__}.name length must be between "
                f"{self.NAME_MIN_LENGTH} and "
                f"{self.NAME_MAX_LENGTH} characters (currently {len(name)})."
            )
        if not self.ALLOW_SLASH and "/" in name:
            raise InvalidCharacterError(
                f"Slashes in {self.__class__.__name__}.name are forbidden."
            )
        if not self.ALLOW_COLON and ":" in name:
            raise InvalidCharacterError(
                f"Colons in {self.__class__.__name__}.name are forbidden."
            )

        self._name = name

    @property
    @abstractmethod
    def _name(self) -> str: ...

    @_name.setter
    @abstractmethod
    def _name(self, value: str) -> None: ...
