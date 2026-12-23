from abc import ABC
from uuid import UUID, uuid4


class UUIDMixin(ABC):
    __slots__ = ()
    _uuid: UUID

    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)
        self._uuid = uuid4()  # ty: ignore[missing-slot]

    @property
    def uuid(self) -> UUID:
        return self._uuid

    def __hash__(self) -> int:
        return hash(self._uuid.int)

    def __eq__(self, /, other: object) -> bool:
        if isinstance(other, UUIDMixin):
            return self._uuid.int == other._uuid.int
        return NotImplemented
