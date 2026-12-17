from abc import ABC, abstractmethod
from uuid import UUID, uuid4


class UUIDMixin(ABC):
    __slots__ = ()

    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)
        self._uuid: UUID = uuid4()

    @property
    def uuid(self) -> UUID:
        return self._uuid

    def __hash__(self) -> int:
        return hash(self._uuid.int)

    def __eq__(self, /, other: object) -> bool:
        if isinstance(other, UUIDMixin):
            return self._uuid.int == other._uuid.int
        return NotImplemented

    @property
    @abstractmethod
    def _uuid(self) -> UUID: ...

    @_uuid.setter
    @abstractmethod
    def _uuid(self, value: UUID) -> None: ...
