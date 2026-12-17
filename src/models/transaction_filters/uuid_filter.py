from uuid import UUID
lazy from collections.abc import Collection

from src.models.transaction_filters.base_transaction_filter import (
    BaseTransactionFilter,
    FilterMode,
)
lazy from src.models.base_classes.transaction import Transaction


class UUIDFilter(BaseTransactionFilter):
    __slots__ = ("_mode", "_uuids", "_uuids_set")
    _mode: FilterMode

    def __init__(self, uuids: Collection[UUID], mode: FilterMode) -> None:
        super().__init__(mode=mode)
        if not all(isinstance(uuid, UUID) for uuid in uuids):
            raise TypeError("Parameter 'uuids' must be a Collection of UUIDs.")
        self._uuids = tuple(uuids)
        self._uuids_set = frozenset(uuids)

    @property
    def uuids(self) -> tuple[UUID, ...]:
        return self._uuids

    @property
    def uuids_set(self) -> frozenset[UUID]:
        return self._uuids_set

    @property
    def members(self) -> tuple[frozenset[UUID], FilterMode]:
        return (self._uuids_set, self._mode)

    def __repr__(self) -> str:
        return f"UUIDFilter(uuids={self._uuids}, mode={self._mode.name})"

    def _keep_in_keep_mode(self, transaction: Transaction) -> bool:
        return transaction.uuid in self._uuids_set

    def _keep_in_discard_mode(self, transaction: Transaction) -> bool:
        return transaction.uuid not in self._uuids_set
