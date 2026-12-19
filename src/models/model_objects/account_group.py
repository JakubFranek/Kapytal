from typing import Any
from uuid import UUID

from src.models.custom_exceptions import NotFoundError
from src.models.mixins.balance_mixin import BalanceMixin
from src.models.mixins.name_mixin import NameMixin
from src.models.mixins.uuid_mixin import UUIDMixin
lazy from src.models.base_classes.account import Account
lazy from src.models.model_objects.currency_objects import CashAmount, Currency
lazy from src.presenters.utilities.event import Event


class AccountGroup(NameMixin, BalanceMixin, UUIDMixin):
    __slots__ = (
        "_balances",
        "_children",
        "_name",
        "_parent",
        "_uuid",
        "event_balance_updated",
    )
    _name: str
    _uuid: UUID
    _balances: tuple[CashAmount, ...]
    event_balance_updated: Event
    _children: list[AccountGroup | Account]

    def __init__(
        self,
        name: str,
        parent: AccountGroup | None = None,
        uuid: UUID | None = None,
    ) -> None:
        super().__init__(name=name)
        if uuid is not None:
            self._uuid = uuid
        self._children = []
        self._parent: AccountGroup | None = None
        self._balances = ()
        if parent is not None:
            self.parent = parent

    @property
    def parent(self) -> AccountGroup | None:
        return self._parent

    @parent.setter
    def parent(self, new_parent: AccountGroup | None) -> None:
        if new_parent is not None and not isinstance(new_parent, AccountGroup):
            raise TypeError("AccountGroup.parent must be an AccountGroup or None.")
        if new_parent in self._children:
            raise ValueError(
                "AccountGroup.parent cannot be set to a child AccountGroup."
            )
        if new_parent is not None and new_parent is self:
            raise ValueError("AccountGroup.parent cannot be set to itself.")
        if self._parent is new_parent:
            return
        if self._parent is not None:
            self._parent._remove_child(self)  # noqa: SLF001
        self._parent = new_parent
        if new_parent is not None:
            new_parent._add_child(self)  # noqa: SLF001

    @property
    def children(self) -> tuple[Account | AccountGroup, ...]:
        return tuple(self._children)

    @property
    def path(self) -> str:
        if self._parent is None:
            return self._name
        return f"{self._parent.path}/{self._name}"

    @property
    def currencies(self) -> frozenset[Currency]:
        result: set[Currency] = set()
        for child in self._children:
            if isinstance(child, AccountGroup):
                result.update(child.currencies)
            elif child.currency is not None:
                result.add(child.currency)
        return frozenset(result)

    @property
    def is_single_currency(self) -> bool:
        """Returns True if the AccountGroup contains items of only one Currency,
        or no Currency at all."""
        return len(self.currencies) <= 1

    @property
    def currency(self) -> Currency | None:
        currencies = self.currencies
        return next(iter(currencies)) if len(currencies) == 1 else None

    @property
    def balances(self) -> tuple[CashAmount, ...]:
        return self._balances

    def __repr__(self) -> str:
        return f"AccountGroup({self.path})"

    def _add_child(
        self, child: AccountGroup | Account, index: int | None = None
    ) -> None:
        """Adds a child AccountGroup or Account to this AccountGroup. Only modifies the
        _children list and does not set the child's parent. Use the parent property of
        the child to set the parent and add it to this AccountGroup.
        Triggers the event_balance_updated event."""

        if child in self._children:
            return
        if index is None:
            self._children.append(child)
        else:
            if index < 0:
                raise ValueError("Parameter 'index' must not be negative.")
            self._children.insert(index, child)
        child.event_balance_updated.append(self._update_balances)
        self._update_balances()

    def _remove_child(self, child: AccountGroup | Account) -> None:
        """Removes a child AccountGroup or Account from this AccountGroup. Only modifies
        the _children list and does not set the child's parent. Use the parent property
        of the child to set the parent to None and remove it from this AccountGroup.
        Triggers the event_balance_updated event."""

        try:
            self._children.remove(child)
        except ValueError as err:
            raise NotFoundError(
                "Parameter 'child' not in this AccountGroup's children."
            ) from err
        child.event_balance_updated.remove(self._update_balances)
        self._update_balances()

    def set_child_index(self, child: Account | AccountGroup, index: int) -> None:
        if index < 0:
            raise ValueError("Parameter 'index' must not be negative.")
        current_index = self.get_child_index(child)
        if current_index == index:
            return
        self._children.pop(current_index)
        self._children.insert(index, child)

    def get_child_index(self, child: Account | AccountGroup) -> int:
        try:
            return self._children.index(child)
        except ValueError as err:
            raise NotFoundError(
                "Parameter 'child' not in this AccountGroup's children."
            ) from err

    def get_balance(self, currency: Currency) -> CashAmount:
        total = currency.zero_amount
        for balance in self._balances:
            total += balance.convert(currency)
        return total

    def _update_balances(self) -> None:
        balances: dict[Currency, CashAmount] = {}
        for child in self._children:
            for balance in child.balances:
                if balance.currency in balances:
                    balances[balance.currency] += balance
                else:
                    balances[balance.currency] = balance
        self._balances = tuple(balances.values())
        self.event_balance_updated()

    def serialize(self) -> dict[str, Any]:
        index = self.parent.get_child_index(self) if self.parent is not None else None
        return {
            "datatype": "AccountGroup",
            "path": self.path,
            "index": index,
            "uuid": str(self.uuid),
        }

    @classmethod
    def deserialize(
        cls,
        data: dict[str, Any],
        account_groups: dict[str, AccountGroup],
    ) -> AccountGroup:
        path: str = data["path"]
        index: int | None = data["index"]
        parent_path, _, name = path.rpartition("/")
        obj = cls(name, uuid=UUID(data["uuid"]))
        if parent_path and index is not None:
            parent = account_groups[parent_path]
            obj.parent = parent
            parent.set_child_index(obj, index)
        return obj
