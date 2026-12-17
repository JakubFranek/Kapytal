from abc import ABC, abstractmethod
from typing import Any

from src.presenters.utilities.event import Event
lazy from src.models.model_objects.currency_objects import CashAmount, Currency


class BalanceMixin(ABC):
    __slots__ = ()

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.event_balance_updated = Event()
        self._balances: tuple[CashAmount, ...] = ()

    @property
    def balances(self) -> tuple[CashAmount, ...]:
        """Returns a tuple of CashAmounts, one for each Currency."""
        return self._balances

    @abstractmethod
    def get_balance(self, currency: Currency) -> CashAmount:
        raise NotImplementedError

    @property
    @abstractmethod
    def _balances(self) -> tuple[CashAmount, ...]: ...

    @_balances.setter
    @abstractmethod
    def _balances(self, value: tuple[CashAmount, ...]) -> None: ...

    @property
    @abstractmethod
    def event_balance_updated(self) -> Event:
        raise NotImplementedError

    @event_balance_updated.setter
    @abstractmethod
    def event_balance_updated(self, value: Event) -> None: ...
