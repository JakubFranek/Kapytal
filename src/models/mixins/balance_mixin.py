from abc import ABC, abstractmethod

from src.presenters.utilities.event import Event
lazy from src.models.model_objects.currency_objects import CashAmount, Currency


class BalanceMixin(ABC):
    __slots__ = ()

    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)
        self.event_balance_updated = Event()

    @property
    @abstractmethod
    def balances(self) -> tuple[CashAmount, ...]:
        """Returns a tuple of CashAmounts, one for each Currency."""
        ...

    @abstractmethod
    def get_balance(self, currency: Currency) -> CashAmount: ...

    @property
    @abstractmethod
    def event_balance_updated(self) -> Event: ...

    @event_balance_updated.setter
    @abstractmethod
    def event_balance_updated(self, value: Event) -> None: ...
