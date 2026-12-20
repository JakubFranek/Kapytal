from typing import Any
lazy from collections.abc import Collection
lazy from datetime import date, datetime
lazy from uuid import UUID

from src.models.base_classes.account import Account
from src.models.base_classes.transaction import Transaction
lazy from src.models.model_objects.attributes import Attribute
lazy from src.models.model_objects.currency_objects import CashAmount, Currency


class ConcreteTransaction(Transaction):
    __slots__ = (
        "_chronological_key",
        "_datetime",
        "_datetime_created",
        "_description",
        "_tags",
        "_uuid",
    )
    _datetime: datetime
    _description: str
    _tags: frozenset[Attribute]
    _chronological_key: str | None

    def __init__(self, description: str, datetime_: datetime) -> None:
        super().__init__()
        self.set_attributes(description=description, datetime_=datetime_)

    def set_attributes(
        self,
        *,
        description: str | None = None,
        datetime_: datetime | None = None,
        block_account_update: bool = False,
    ) -> None:
        if description is None:
            description = self._description
        if datetime_ is None:
            datetime_ = self._datetime

        self._validate_description(description)
        self._validate_datetime(datetime_)
        self._set_common_attributes(
            description=description,
            datetime_=datetime_,
            block_account_update=block_account_update,
        )

    def is_account_related(self, account: Account) -> bool:
        raise NotImplementedError

    def is_accounts_related(self, accounts: Collection[Account]) -> bool:
        raise NotImplementedError

    def prepare_for_deletion(self) -> None: ...

    def serialize(self) -> dict[str, Any]:
        raise NotImplementedError

    @staticmethod
    def deserialize(data: dict[str, Any]) -> ConcreteTransaction:
        raise NotImplementedError


class ConcreteAccount(Account):
    __slots__ = (
        "_balances",
        "_name",
        "_parent",
        "_uuid",
        "allow_update_balance",
        "event_balance_updated",
    )
    allow_update_balance: bool
    _uuid: UUID

    @property
    def transactions(self) -> tuple[Transaction, ...]:
        return super().transactions

    @property
    def currency(self) -> Currency | None:
        return super().currency

    @property
    def balances(self) -> tuple[CashAmount, ...]:
        return ()

    def get_balance(self, currency: Currency, date_: date | None = None) -> CashAmount:
        return super().get_balance(currency, date_)

    def serialize(self) -> dict[str, Any]:
        raise NotImplementedError

    @staticmethod
    def deserialize(data: dict[str, Any]) -> ConcreteAccount:
        raise NotImplementedError

    def update(self) -> None: ...
