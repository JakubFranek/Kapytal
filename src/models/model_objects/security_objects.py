import copy
import logging
import string
from abc import ABC, abstractmethod
from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import Enum, auto
from itertools import groupby
from types import NoneType
from typing import Any
from uuid import UUID
lazy from collections.abc import Collection

from src.models.base_classes.account import Account, UnrelatedAccountError
from src.models.base_classes.transaction import Transaction
from src.models.custom_exceptions import InvalidCharacterError, TransferSameAccountError
from src.models.mixins.name_mixin import NameMixin
from src.models.mixins.uuid_mixin import UUIDMixin
from src.models.model_objects.cash_objects import CashAccount, CashRelatedTransaction
from src.models.model_objects.currency_objects import (
    CashAmount,
    ConversionFactorNotFoundError,
    Currency,
    CurrencyError,
)
from src.models.user_settings import user_settings
from src.presenters.utilities.event import Event
from src.utilities.number_utils import get_decimal_exponent
lazy from src.models.model_objects.account_group import AccountGroup
lazy from src.models.model_objects.attributes import Attribute


class PriceNotFoundError(ValueError):
    """Raised when Security price does not exist."""


class SecurityTransactionType(Enum):
    BUY = auto()
    SELL = auto()
    DIVIDEND = auto()


class SharesType(Enum):
    BOUGHT = auto()
    SOLD = auto()
    TRANSFERRED = auto()
    PAID_DIVIDEND = auto()


class Security(NameMixin, UUIDMixin):
    __slots__ = (
        "_currency",
        "_earliest_date",
        "_latest_date",
        "_latest_price",
        "_name",
        "_price_decimals",
        "_price_history",
        "_price_history_pairs",
        "_recalculate_price_history_pairs",
        "_shares_decimals",
        "_symbol",
        "_type",
        "_uuid",
        "event_price_updated",
    )

    ALLOW_SLASH = True
    TYPE_MIN_LENGTH = 1
    TYPE_MAX_LENGTH = 32
    SYMBOL_MIN_LENGTH = 0
    SYMBOL_MAX_LENGTH = 8
    SYMBOL_ALLOWED_CHARS = string.ascii_letters + string.digits + "."
    SHARES_DECIMALS_MAX = 18

    def __init__(
        self,
        name: str,
        symbol: str,
        type_: str,
        currency: Currency,
        shares_decimals: int,
    ) -> None:
        super().__init__(name=name)
        self.symbol = symbol
        self.type_ = type_

        if not isinstance(currency, Currency):
            raise TypeError("Security.currency must be a Currency.")
        self._currency = currency

        if not isinstance(shares_decimals, int):
            raise TypeError("Security.shares_decimals must be an integer.")
        if shares_decimals < 0:
            raise ValueError("Security.shares_decimals must not be negative.")
        if shares_decimals > self.SHARES_DECIMALS_MAX:
            raise ValueError(
                "Security.shares_decimals must be less than or equal to "
                f"{self.SHARES_DECIMALS_MAX}."
            )
        self._shares_decimals = shares_decimals

        self._price_history: dict[date, CashAmount] = {}
        self._price_history_pairs: tuple[tuple[date, CashAmount], ...] = ()
        self._price_decimals = 0
        self._recalculate_price_history_pairs = False
        self.event_price_updated = Event()

    @property
    def type_(self) -> str:
        return self._type

    @type_.setter
    def type_(self, value: str) -> None:
        if not isinstance(value, str):
            raise TypeError("Security.type_ must be a string.")
        if len(value) < self.TYPE_MIN_LENGTH or len(value) > self.TYPE_MAX_LENGTH:
            raise ValueError(
                "Security.type_ length must be within "
                f"{self.TYPE_MIN_LENGTH} and {self.TYPE_MAX_LENGTH}"
            )

        self._type = value

    @property
    def currency(self) -> Currency:
        return self._currency

    @property
    def symbol(self) -> str:
        return self._symbol

    @symbol.setter
    def symbol(self, value: str) -> None:
        if not isinstance(value, str):
            raise TypeError("Security.symbol must be a string.")
        if len(value) < self.SYMBOL_MIN_LENGTH or len(value) > self.SYMBOL_MAX_LENGTH:
            raise ValueError(
                "Security.symbol length must be within "
                f"{self.SYMBOL_MIN_LENGTH} and {self.SYMBOL_MAX_LENGTH}"
            )
        if any(char not in self.SYMBOL_ALLOWED_CHARS for char in value):
            raise InvalidCharacterError(
                "Security.symbol can contain only ASCII letters, digits or a period."
            )

        value_capitalized = value.upper()
        self._symbol = value_capitalized

    @property
    def price(self) -> CashAmount:
        if hasattr(self, "_latest_price"):
            return self._latest_price
        return CashAmount(Decimal("NaN"), self._currency)

    @property
    def earliest_date(self) -> date | None:
        if hasattr(self, "_earliest_date"):
            return self._earliest_date
        return None

    @property
    def latest_date(self) -> date | None:
        if hasattr(self, "_latest_date"):
            return self._latest_date
        return None

    @property
    def price_history(self) -> dict[date, CashAmount]:
        return self._price_history

    @property
    def price_history_pairs(self) -> tuple[tuple[date, CashAmount], ...]:
        if self._recalculate_price_history_pairs:
            pairs = sorted(self._price_history.items())
            self._price_history_pairs = tuple(pairs)
            self._recalculate_price_history_pairs = False
        return self._price_history_pairs

    @property
    def decimal_price_history_pairs(self) -> tuple[tuple[date, Decimal], ...]:
        return tuple(
            (date_, price.value_normalized) for date_, price in self.price_history_pairs
        )

    @property
    def shares_decimals(self) -> int:
        return self._shares_decimals

    @property
    def price_decimals(self) -> int:
        return self._price_decimals

    def __repr__(self) -> str:
        return f"Security('{self._name}')"

    def __str__(self) -> str:
        return self._name

    def get_price(self, date_: date | None = None) -> CashAmount:
        if date_ is None:
            return self.price
        try:
            return self._price_history[date_]
        except KeyError:
            index = bisect_right(self.price_history_pairs, date_, key=lambda x: x[0])
            if index:  # zero if date_ is earliest or history is empty
                _, price = self.price_history_pairs[index - 1]
                return price
            if self._price_history_pairs:
                earliest_date, price = self._price_history_pairs[0]
                logging.warning(
                    f"{self!s}: no earlier price found for {date_}, "
                    f"returning {price} for {earliest_date}"
                )
                return price
            logging.warning(f"{self!s}: no price found, returning CashAmount('NaN')")
            return CashAmount(Decimal("NaN"), self._currency)

    def set_price(self, date_: date, price: CashAmount, *, update: bool = True) -> None:
        self._validate_date(date_)
        self._validate_price(price)
        self._price_history[date_] = price
        if update:
            self.update_values()

    def set_prices(
        self,
        date_price_tuples: Collection[tuple[date, CashAmount]],
        *,
        update: bool = True,
    ) -> None:
        for date_, price in date_price_tuples:
            self._validate_date(date_)
            self._validate_price(price)
            self._price_history[date_] = price
        if update:
            self.update_values()

    def delete_price(self, date_: date, *, update: bool = True) -> None:
        del self._price_history[date_]
        if update:
            self.update_values()

    def calculate_return(
        self, start: date | None = None, end: date | None = None
    ) -> Decimal:
        """Returns the Security return as a percentage."""
        if not hasattr(self, "_earliest_date") or self._earliest_date is None:
            return Decimal("NaN")
        if start is None:
            start = self._earliest_date
        if start < self._earliest_date:
            return Decimal("NaN")

        price_end = self.get_price(end).value_normalized
        price_start = self.get_price(start).value_normalized
        if price_start == 0:
            return Decimal("NaN")

        return Decimal(100 * (price_end / price_start - 1))

    def serialize(self) -> dict[str, Any]:
        date_price_pairs = [
            (
                date_.strftime("%Y-%m-%d"),
                str(price.value_normalized),
            )
            for date_, price in self.price_history_pairs
        ]
        return {
            "datatype": "Security",
            "name": self._name,
            "symbol": self._symbol,
            "type": self._type,
            "currency_code": self._currency.code,
            "shares_decimals": self._shares_decimals,
            "uuid": str(self._uuid),
            "date_price_pairs": date_price_pairs,
        }

    @staticmethod
    def deserialize(
        data: dict[str, Any],
        currencies: dict[str, Currency],
    ) -> Security:
        name = data["name"]
        symbol = data["symbol"]
        type_ = data["type"]
        security_currency = currencies[data["currency_code"]]
        shares_decimals = data["shares_decimals"]

        obj = Security(name, symbol, type_, security_currency, shares_decimals)

        date_price_pairs: list[list[str]] = data["date_price_pairs"]
        for date_, value in date_price_pairs:
            price = CashAmount(value, obj.currency)
            if not price.is_finite():
                logging.warning(f"{obj!s}: skipping price {value} for {date_}")
                continue
            obj.set_price(date.fromisoformat(date_), price, update=False)
        obj.update_values()
        obj._uuid = UUID(data["uuid"])
        return obj

    def update_values(self) -> None:
        if len(self._price_history) == 0:
            self._earliest_date = None
            self._latest_date = None
            latest_price = CashAmount(Decimal("NaN"), self._currency)
        else:
            self._earliest_date = min(date_ for date_ in self._price_history)
            self._latest_date = max(date_ for date_ in self._price_history)
            latest_price = self._price_history[self._latest_date]

        previous_latest_price = (
            self._latest_price if hasattr(self, "_latest_price") else None
        )
        self._latest_price = latest_price

        self._price_decimals = max(
            (
                get_decimal_exponent(price.value_normalized)
                for price in self._price_history.values()
            ),
            default=0,
        )

        self._recalculate_price_history_pairs = True
        if previous_latest_price != latest_price:
            self.event_price_updated()

    def _validate_date(self, date_: date) -> None:
        if not isinstance(date_, date):
            raise TypeError("Parameter 'date_' must be a date.")

    def _validate_price(self, price: CashAmount) -> None:
        if not isinstance(price, CashAmount):
            raise TypeError("Parameter 'price' must be a CashAmount.")
        if price.currency != self._currency:
            raise CurrencyError("Security.currency and price.currency must match.")
        if not price.is_finite():
            raise ValueError("Parameter 'price' must be finite.")


class SecurityAccount(Account):
    __slots__ = (
        "_balances",
        "_related_securities",
        "_securities_history",
        "_transactions",
    )
    _balances: tuple[CashAmount, ...]

    def __init__(self, name: str, parent: AccountGroup | None = None) -> None:
        self._securities_history: list[tuple[datetime, dict[Security, Decimal]]] = []
        self._transactions: list[SecurityRelatedTransaction] = []
        self._related_securities: frozenset[Security] = frozenset()
        self._balances = ()

        # calling super() after initializing _balances to ensure that balance update
        # calculations are done correctly when the parent is set in the call
        super().__init__(name, parent)

        # allow_update_balance attribute is used to block updating the balance
        # when a transaction is added or removed during deserialization
        self.allow_update_balance = True

    @property
    def securities(self) -> dict[Security, Decimal]:
        if len(self._securities_history) == 0:
            return {}
        return copy.copy(self._securities_history[-1][1])

    @property
    def transactions(self) -> tuple[SecurityRelatedTransaction, ...]:
        return tuple(self._transactions)

    @property
    def currency(self) -> Currency | None:
        currencies = {security.currency for security in self._related_securities}
        if len(currencies) == 1:
            return next(iter(currencies))
        return None

    @property
    def related_securities(self) -> frozenset[Security]:
        return self._related_securities

    @property
    def balances(self) -> tuple[CashAmount, ...]:
        return self._balances

    def get_balance(self, currency: Currency, date_: date | None = None) -> CashAmount:
        if date_ is None:
            return sum(
                (balance.convert(currency) for balance in self._balances),
                start=currency.zero_amount,
            )
        index = bisect_right(self._securities_history, date_, key=lambda x: x[0].date())
        if index:
            _, security_dict = self._securities_history[index - 1]
            balances = self._calculate_balances(security_dict, date_)
            return sum(
                (balance.convert(currency, date_) for balance in balances),
                start=currency.zero_amount,
            )
        return currency.zero_amount

    def get_shares_for_datetime(
        self, security: Security, datetime_: datetime | None = None
    ) -> Decimal:
        """Returns number of shares for the specified security at the specified
        datetime.
        Raises ValueError if security not found in SecurityAccount, or if datetime
        precedes SecurityAccount history."""

        if datetime_ is None:
            if security in self.securities:
                return self.securities[security]
            raise ValueError(
                f"Security '{security.name}' not found in this SecurityAccount."
            )
        index = bisect_right(self._securities_history, datetime_, key=lambda x: x[0])
        if index:
            _, security_dict = self._securities_history[index - 1]
            if security in security_dict:
                return security_dict[security]
            raise ValueError(
                f"Security '{security.name}' not found in this SecurityAccount."
            )
        raise ValueError("Datetime not found in SecurityAccount history.")

    def _update_balances(self) -> None:
        if len(self._securities_history) == 0:
            self._balances = ()
        else:
            self._balances = self._calculate_balances(self._securities_history[-1][1])
        self.event_balance_updated()

    @staticmethod
    def _calculate_balances(
        security_dict: dict[Security, Decimal], date_: date | None = None
    ) -> tuple[CashAmount, ...]:
        balances: dict[Currency, CashAmount] = {}
        for security, shares in security_dict.items():
            if shares == 0:
                continue  # the price can be unknown (NaN)
            amount = security.get_price(date_) * shares
            currency = amount.currency
            if currency not in balances:
                balances[currency] = currency.zero_amount
            balances[currency] += amount
        return tuple(balances.values())

    def add_transaction(self, transaction: SecurityRelatedTransaction) -> None:
        self._validate_transaction(transaction)
        self._transactions.append(transaction)
        if self.allow_update_balance:
            self.update()

    def remove_transaction(self, transaction: SecurityRelatedTransaction) -> None:
        self._validate_transaction(transaction)
        self._transactions.remove(transaction)
        if self.allow_update_balance:
            self.update()

    def update(self) -> None:
        old_holdings: set[Security] = (
            set(self._securities_history[-1][1]) if self._securities_history else set()
        )

        self._transactions.sort(key=lambda x: x.chronological_key)

        securities_history: list[tuple[datetime, dict[Security, Decimal]]] = []
        running_holdings: dict[Security, Decimal] = {}
        related_securities: set[Security] = set()

        for transaction in self._transactions:
            sec = transaction.security
            new_shares = running_holdings.get(sec, Decimal(0)) + transaction.get_shares(
                self
            )
            running_holdings[sec] = new_shares

            securities_history.append((transaction.datetime_, running_holdings.copy()))
            related_securities.add(sec)

        new_holdings = set(running_holdings)
        for security in old_holdings - new_holdings:
            if self._update_balances in security.event_price_updated:
                security.event_price_updated.remove(self._update_balances)
        for security in new_holdings - old_holdings:
            if self._update_balances not in security.event_price_updated:
                security.event_price_updated.append(self._update_balances)

        self._securities_history = securities_history
        self._related_securities = frozenset(related_securities)
        self._update_balances()

    def serialize(self) -> dict[str, Any]:
        index = self._parent.children.index(self) if self._parent is not None else None
        return {
            "datatype": "SecurityAccount",
            "path": self.path,
            "index": index,
            "uuid": str(self._uuid),
        }

    @staticmethod
    def deserialize(
        data: dict[str, Any], account_group_dict: dict[str, AccountGroup]
    ) -> SecurityAccount:
        path: str = data["path"]
        parent_path, _, name = path.rpartition("/")

        obj = SecurityAccount(name)
        obj._uuid = UUID(data["uuid"])

        if parent_path:
            parent = account_group_dict[parent_path]
            parent._add_child(obj)  # noqa: SLF001
            obj._parent = parent
        return obj

    def get_average_amount_per_share(
        self,
        security: Security,
        datetime_: datetime | None = None,  # latest datetime if None
        currency: Currency | None = None,  # Security.currency if None
        type_: SecurityTransactionType = SecurityTransactionType.BUY,
    ) -> CashAmount:
        if not isinstance(security, Security):
            raise TypeError("Parameter 'security' must be a Security.")
        if not isinstance(datetime_, (datetime, NoneType)):
            raise TypeError("Parameter 'datetime_' must be a datetime or None.")
        if not isinstance(currency, (Currency, NoneType)):
            raise TypeError("Parameter 'currency' must be a Currency or None.")
        if datetime_ is None and (
            len(self._securities_history) == 0
            or security not in self._related_securities
        ):
            raise ValueError(
                f"Security {security.name} is not related to this SecurityAccount."
            )
        if datetime_ is not None:
            for _datetime, security_dict in reversed(self._securities_history):
                if _datetime <= datetime_ and security in security_dict:
                    break  # OK
            else:
                raise ValueError(
                    f"Security {security.name} is not in this SecurityAccount."
                )

        if currency is None:
            currency = security.currency

        if type_ == SecurityTransactionType.BUY:
            return self.get_cost_basis(security, currency, datetime_).average

        trades = [
            transaction
            for transaction in self._transactions
            if isinstance(transaction, SecurityTransaction)
            and transaction.security == security
            and transaction.type_ == type_
            and (datetime_ is None or transaction.datetime_ <= datetime_)
        ]
        shares = sum((trade.shares for trade in trades), start=Decimal(0))
        amount = sum(
            (_get_converted_amount(trade, currency) for trade in trades),
            start=currency.zero_amount,
        )
        return _get_average(shares, amount)

    def get_cost_basis(
        self,
        security: Security,
        currency: Currency,
        datetime_: datetime | None = None,  # latest datetime if None
    ) -> CostBasis:
        """Calculates the cost of shares with the moving average cost method. If shares
        were transferred to this SecurityAccount, their cost depends on the sender, so
        the transactions of all senders are included."""

        costs: defaultdict[SecurityAccount, CostBasis] = defaultdict(
            lambda: CostBasis(currency)
        )
        for transaction in self._get_transactions_for_cost_basis(security, datetime_):
            if isinstance(transaction, SecurityTransfer):
                cost = costs[transaction.sender].send(transaction)
                costs[transaction.recipient].receive(transaction.shares, cost)
                continue
            cost = costs[transaction.security_account]
            amount = _get_converted_amount(transaction, currency)
            if transaction.type_ == SecurityTransactionType.BUY:
                cost.buy(transaction.shares, amount)
            else:
                cost.sell(transaction.shares, amount)
        return costs[self]

    def _get_transactions_for_cost_basis(
        self, security: Security, datetime_: datetime | None
    ) -> list[SecurityTransaction | SecurityTransfer]:
        """Returns the transactions in the order in which they must be processed. If the
        time is the same, shares are bought first, then transferred and then sold."""

        purchases: list[SecurityTransaction] = []
        sales: list[SecurityTransaction] = []
        transfers: set[SecurityTransfer] = set()
        accounts = [self]
        for account in accounts:  # the list is extended within the loop
            for transaction in account._transactions:  # noqa: SLF001
                if transaction.security != security or (
                    datetime_ is not None and transaction.datetime_ > datetime_
                ):
                    continue
                if isinstance(transaction, SecurityTransfer):
                    transfers.add(transaction)
                    if transaction.sender not in accounts:
                        accounts.append(transaction.sender)
                elif isinstance(transaction, SecurityTransaction):
                    if transaction.type_ == SecurityTransactionType.BUY:
                        purchases.append(transaction)
                    elif transaction.type_ == SecurityTransactionType.SELL:
                        sales.append(transaction)

        # sorting is stable, so the order of transactions of the same time is kept
        return sorted(
            (*purchases, *_sort_transfers(transfers, purchases), *sales),
            key=lambda t: t.datetime_,
        )

    def get_shares(self, security: Security, type_: SharesType) -> Decimal:
        transactions = {t for t in self._transactions if t.security == security}
        if type_ == SharesType.TRANSFERRED:
            return sum(
                (
                    t.get_shares(self)
                    for t in transactions
                    if isinstance(t, SecurityTransfer)
                ),
                start=Decimal(0),
            )

        if type_ == SharesType.BOUGHT:
            transaction_type = SecurityTransactionType.BUY
        elif type_ == SharesType.SOLD:
            transaction_type = SecurityTransactionType.SELL
        elif type_ == SharesType.PAID_DIVIDEND:
            transaction_type = SecurityTransactionType.DIVIDEND
        else:
            raise TypeError("Parameter 'type_' must be a SharesType.")
        return sum(
            (
                t.shares
                for t in transactions
                if isinstance(t, SecurityTransaction) and t.type_ == transaction_type
            ),
            start=Decimal(0),
        )

    def _validate_transaction(self, transaction: SecurityRelatedTransaction) -> None:
        if not isinstance(transaction, SecurityRelatedTransaction):
            raise TypeError(
                "Parameter 'transaction' must be a SecurityRelatedTransaction."
            )
        if not transaction.is_account_related(self):
            raise UnrelatedAccountError(
                "This SecurityAccount is not related to the provided "
                "SecurityRelatedTransaction."
            )


class CostBasis:
    """The cost of the shares of one Security in one SecurityAccount, calculated with
    the moving average cost method: a sale or transfer removes shares for their current
    average price, and only the remaining shares affect the average.

    More shares can be sold than are held, for example to model a mortgage. The cost of
    the missing shares is negative: it is the amount received for them, until they are
    bought back. All purchases are therefore always either held or realized."""

    __slots__ = ("bought", "held", "realized", "sent", "shares")

    def __init__(self, currency: Currency) -> None:
        self.shares = Decimal(0)
        self.bought = currency.zero_amount  # cost of all purchases
        self.held = currency.zero_amount  # cost of shares which are still held
        self.realized = currency.zero_amount  # cost of shares which were sold
        self.sent: dict[SecurityTransfer, CashAmount] = {}  # cost of sent shares

    @property
    def average(self) -> CashAmount:
        """The average price of the held shares, NaN if there are none."""

        return _get_average(self.shares, self.held)

    def buy(self, shares: Decimal, cost: CashAmount) -> None:
        self.bought += cost
        self.receive(shares, cost)

    def sell(self, shares: Decimal, amount: CashAmount) -> None:
        missing = min(max(shares - self.shares, Decimal(0)), shares)
        amount_missing, _ = _split(amount, missing, shares)
        self.realized += self._remove(shares) + amount_missing
        self.held -= amount_missing

    def receive(self, shares: Decimal, cost: CashAmount) -> None:
        missing = min(max(-self.shares, Decimal(0)), shares)
        cost_missing, cost_added = _split(cost, missing, shares)
        amount_missing, self.held = _split(self.held, missing, -self.shares)
        self.realized += cost_missing + amount_missing
        self.held += cost_added
        self.shares += shares

    def send(self, transfer: SecurityTransfer) -> CashAmount:
        """Returns the cost of the sent shares."""

        cost = self._remove(transfer.shares)
        self.sent[transfer] = cost
        return cost

    def _remove(self, shares: Decimal) -> CashAmount:
        available = min(max(self.shares, Decimal(0)), shares)
        cost, self.held = _split(self.held, available, self.shares)
        self.shares -= shares
        return cost


def _split(
    amount: CashAmount, part: Decimal, whole: Decimal
) -> tuple[CashAmount, CashAmount]:
    """Splits the amount of the whole into those of the part and of the rest. If one of
    them is empty, its amount is zero even if the whole amount is unknown (NaN)."""

    zero = amount.currency.zero_amount
    if part == whole:
        return amount, zero
    if part == 0:
        return zero, amount
    amount_part = amount * part / whole
    return amount_part, amount - amount_part


def _get_average(shares: Decimal, price: CashAmount) -> CashAmount:
    return price / shares if shares != 0 else CashAmount("NaN", price.currency)


def _get_converted_amount(
    transaction: SecurityTransaction, currency: Currency
) -> CashAmount:
    """Uses the exchange rate of the day of the transaction. NaN if there is none."""

    try:
        price = transaction.amount_per_share.convert(currency, transaction.date_)
    except ConversionFactorNotFoundError:
        return CashAmount("NaN", currency)
    return price * transaction.shares


def _sort_transfers(
    transfers: Collection[SecurityTransfer], trades: Collection[SecurityTransaction]
) -> list[SecurityTransfer]:
    """Sorts transfers by time. If the time is the same, an account receives shares
    before it sends them. If accounts send shares to each other at the same time,
    an account which already has some shares is the first one."""

    result: list[SecurityTransfer] = []
    transfers = sorted(transfers, key=lambda t: t.chronological_key)
    for datetime_, group in groupby(transfers, key=lambda t: t.datetime_):
        pending = list(group)
        while pending:
            recipients = {transfer.recipient for transfer in pending}
            ready = [t for t in pending if t.sender not in recipients]
            if not ready:
                owners = {
                    t.security_account for t in trades if t.datetime_ <= datetime_
                }
                owners.update(transfer.recipient for transfer in result)
                ready = [t for t in pending if t.sender in owners][:1] or pending[:1]
            result.extend(ready)
            pending = [transfer for transfer in pending if transfer not in ready]
    return result


class SecurityRelatedTransaction(Transaction, ABC):
    __slots__ = ("_security", "_shares")
    _security: Security
    _shares: Decimal

    def __init__(
        self,
    ) -> None:
        super().__init__()
        self._security: Security
        self._shares: Decimal

    @property
    def security(self) -> Security:
        return self._security

    @property
    def shares(self) -> Decimal:
        return self._shares

    def get_shares(self, account: SecurityAccount | None = None) -> Decimal:
        """If account is SecurityAccount, returns the change in shares
        related to that SecurityAccount with the correct sign (zero for dividends).
        If account is None, returns shares with the correct sign."""

        if not isinstance(account, (SecurityAccount, NoneType)):
            raise TypeError("Parameter 'account' must be a SecurityAccount or None.")
        if account is not None and not self.is_account_related(account):
            raise UnrelatedAccountError(
                f"SecurityAccount '{account.name}' is not related to this "
                f"{self.__class__.__name__}."
            )
        return self._get_shares(account)

    def _validate_security(self, security: Security) -> None:
        if not isinstance(security, Security):
            raise TypeError(f"{self.__class__.__name__}.security must be a Security.")

    def _validate_shares(
        self, value: Decimal | int | str, shares_decimals: int
    ) -> None:
        if not isinstance(value, Decimal | int | str):
            raise TypeError(
                f"{self.__class__.__name__}.shares must be a Decimal, integer "
                "or a string containing a number."
            )
        _value = Decimal(value)
        if not _value.is_finite() or _value <= 0:
            raise ValueError(
                f"{self.__class__.__name__}.shares must be a finite positive number."
            )
        _value_decimals = get_decimal_exponent(_value)
        if _value_decimals > shares_decimals:
            raise ValueError(
                f"{self.__class__.__name__}.shares must have maximum "
                f"{shares_decimals} decimals."
            )

    @abstractmethod
    def _get_shares(self, account: SecurityAccount | None) -> Decimal: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class _SecurityTransactionState:
    """Validated attributes of a SecurityTransaction."""

    description: str
    datetime_: datetime
    type_: SecurityTransactionType
    security: Security
    shares: Decimal
    amount_per_share: CashAmount
    security_account: SecurityAccount
    cash_account: CashAccount


@dataclass(frozen=True, slots=True, kw_only=True)
class _SecurityTransferState:
    """Validated attributes of a SecurityTransfer."""

    description: str
    datetime_: datetime
    security: Security
    shares: Decimal
    sender: SecurityAccount
    recipient: SecurityAccount


class SecurityTransaction(CashRelatedTransaction, SecurityRelatedTransaction):
    __slots__ = (
        "_amount",
        "_amount_negative",
        "_amount_per_share",
        "_cash_account",
        "_security_account",
        "_type",
    )
    _type: SecurityTransactionType
    _amount_per_share: CashAmount
    _security_account: SecurityAccount
    _cash_account: CashAccount
    _amount: CashAmount
    _amount_negative: CashAmount

    def __init__(
        self,
        description: str,
        datetime_: datetime,
        type_: SecurityTransactionType,
        security: Security,
        shares: Decimal | int | str,
        amount_per_share: CashAmount,
        security_account: SecurityAccount,
        cash_account: CashAccount,
        uuid: UUID | None = None,
    ) -> None:
        super().__init__()
        if uuid is not None:
            self._uuid = uuid
        self.set_attributes(
            description=description,
            datetime_=datetime_,
            type_=type_,
            security=security,
            shares=shares,
            amount_per_share=amount_per_share,
            security_account=security_account,
            cash_account=cash_account,
        )

    @property
    def type_(self) -> SecurityTransactionType:
        return self._type

    @property
    def security_account(self) -> SecurityAccount:
        return self._security_account

    @property
    def cash_account(self) -> CashAccount:
        return self._cash_account

    @property
    def amount_per_share(self) -> CashAmount:
        return self._amount_per_share

    @property
    def amount(self) -> CashAmount:
        return self._amount

    @property
    def currency(self) -> Currency:
        return self._cash_account.currency

    @property
    def currencies(self) -> tuple[Currency]:
        return (self._cash_account.currency,)

    def __repr__(self) -> str:
        return (
            f"SecurityTransaction({self._type.name}, "
            f"security='{self._security.symbol}', "
            f"shares={self._shares}, "
            f"{self._datetime.strftime('%Y-%m-%d')})"
        )

    def is_account_related(self, account: Account) -> bool:
        return account in {self._security_account, self._cash_account}

    def is_accounts_related(self, accounts: Collection[Account]) -> bool:
        return self._security_account in accounts or self._cash_account in accounts

    def prepare_for_deletion(self) -> None:
        self._cash_account.remove_transaction(self)
        self._security_account.remove_transaction(self)

    def serialize(self) -> dict[str, Any]:
        return {
            "datatype": "SecurityTransaction",
            "description": self._description,
            "datetime": self._datetime.replace(microsecond=0).isoformat(),
            "type": self._type.name,
            "security_name": self._security.name,
            "shares": str(self._shares),
            "amount_per_share": self._amount_per_share.serialize(),
            "security_account_path": self._security_account.path,
            "cash_account_path": self._cash_account.path,
            "tag_names": sorted(tag.name for tag in self._tags),
            "datetime_created": self._datetime_created.isoformat(),
            "uuid": str(self._uuid),
        }

    @staticmethod
    def deserialize(
        data: dict[str, Any],
        accounts: dict[str, Account],
        currencies: dict[str, Currency],
        securities: dict[str, Security],
        tags: dict[str, Attribute],
    ) -> SecurityTransaction:
        description = data["description"]
        datetime_ = datetime.fromisoformat(data["datetime"])
        if datetime_.tzinfo is None:
            datetime_ = datetime_.replace(tzinfo=user_settings.settings.time_zone)

        type_ = SecurityTransactionType[data["type"]]
        shares = Decimal(data["shares"])

        amount_per_share = CashAmount.deserialize(data["amount_per_share"], currencies)
        security = securities[data["security_name"]]
        cash_account = accounts[data["cash_account_path"]]
        if not isinstance(cash_account, CashAccount):
            raise TypeError(
                f"Account '{cash_account.name}' is not a CashAccount. "
                "Cannot deserialize SecurityTransaction."
            )
        security_account = accounts[data["security_account_path"]]
        if not isinstance(security_account, SecurityAccount):
            raise TypeError(
                f"Account '{security_account.name}' is not a SecurityAccount. "
                "Cannot deserialize SecurityTransaction."
            )

        obj = SecurityTransaction(
            description=description,
            datetime_=datetime_,
            type_=type_,
            security=security,
            shares=shares,
            amount_per_share=amount_per_share,
            security_account=security_account,
            cash_account=cash_account,
            uuid=UUID(data["uuid"]),
        )
        obj._datetime_created = datetime.fromisoformat(data["datetime_created"])
        obj.add_tags([tags[name] for name in data.get("tag_names", ())])
        return obj

    def set_attributes(
        self,
        *,
        description: str | None = None,
        datetime_: datetime | None = None,
        type_: SecurityTransactionType | None = None,
        security: Security | None = None,
        shares: Decimal | int | str | None = None,
        amount_per_share: CashAmount | None = None,
        security_account: SecurityAccount | None = None,
        cash_account: CashAccount | None = None,
    ) -> None:
        state = self.validate_attributes(
            description=description,
            datetime_=datetime_,
            type_=type_,
            security=security,
            shares=shares,
            amount_per_share=amount_per_share,
            security_account=security_account,
            cash_account=cash_account,
        )
        self.apply_state(state)

    def validate_attributes(
        self,
        *,
        description: str | None = None,
        datetime_: datetime | None = None,
        type_: SecurityTransactionType | None = None,
        security: Security | None = None,
        shares: Decimal | int | str | None = None,
        amount_per_share: CashAmount | None = None,
        security_account: SecurityAccount | None = None,
        cash_account: CashAccount | None = None,
    ) -> _SecurityTransactionState:
        """Returns the state resulting from the provided attributes if they are all
        valid. Parameters set to None keep their value."""

        if description is None:
            description = self._description
        if datetime_ is None:
            datetime_ = self._datetime
        if type_ is None:
            type_ = self._type
        if security is None:
            security = self._security
        if shares is None:
            shares = self._shares
        if amount_per_share is None:
            amount_per_share = self._amount_per_share
        if security_account is None:
            security_account = self._security_account
        if cash_account is None:
            cash_account = self._cash_account

        self._validate_type(type_)
        self._validate_description(description)
        self._validate_datetime(datetime_)
        self._validate_security(security)
        self._validate_shares(shares, security.shares_decimals)
        self._validate_cash_account(cash_account, security.currency)
        self._validate_security_account(security_account)
        self._validate_amount(amount_per_share, cash_account.currency)
        return _SecurityTransactionState(
            description=description,
            datetime_=datetime_,
            type_=type_,
            security=security,
            shares=Decimal(shares).normalize(),
            amount_per_share=amount_per_share,
            security_account=security_account,
            cash_account=cash_account,
        )

    def get_amount_for_tag(self, tag: Attribute) -> CashAmount:
        if self._type != SecurityTransactionType.DIVIDEND:
            raise ValueError(
                "Only Dividend SecurityTransactions have a relevant Tag amount."
            )
        if tag not in self._tags:
            raise ValueError(
                f"Tag '{tag.name}' not found in this SecurityTransaction's tags."
            )
        return self._amount

    def apply_state(self, state: _SecurityTransactionState) -> None:
        """Sets a state returned by validate_attributes of this object. The object
        must not be changed between the two calls."""

        values_changed = hasattr(self, "_type") and (
            self._type != state.type_
            or self._security != state.security
            or self._shares != state.shares
            or self._amount_per_share != state.amount_per_share
        )
        datetime_changed = self._set_common_attributes(
            description=state.description,
            datetime_=state.datetime_,
        )
        self._type = state.type_
        self._security = state.security
        self._shares = state.shares
        self._amount_per_share = state.amount_per_share

        self._update_cached_data()
        with self._reassigning_accounts(
            (getattr(self, "_security_account", None), state.security_account),
            (getattr(self, "_cash_account", None), state.cash_account),
            update=datetime_changed or values_changed,
        ):
            self._security_account = state.security_account
            self._cash_account = state.cash_account

    def _update_cached_data(self) -> None:
        self._amount = self._shares * self._amount_per_share
        self._amount_negative = -self._amount

    def _validate_type(self, type_: SecurityTransactionType) -> None:
        if not isinstance(type_, SecurityTransactionType):
            raise TypeError(
                "SecurityTransaction.type_ must be a SecurityTransactionType."
            )

    def _validate_security_account(self, new_account: SecurityAccount) -> None:
        if not isinstance(new_account, SecurityAccount):
            raise TypeError(
                "SecurityTransaction.security_account must be a SecurityAccount."
            )

    def _validate_cash_account(self, account: CashAccount, currency: Currency) -> None:
        if not isinstance(account, CashAccount):
            raise TypeError("SecurityTransaction.cash_account must be a CashAccount.")
        if account.currency != currency:
            raise CurrencyError(
                "The currencies of SecurityTransaction.security and "
                "SecurityTransaction.cash_account must match."
            )

    def _validate_amount(self, amount: CashAmount, currency: Currency) -> None:
        if not isinstance(amount, CashAmount):
            raise TypeError("SecurityTransaction amounts must be CashAmounts.")
        if not amount.is_finite() or amount.is_negative():
            raise ValueError(
                "SecurityTransaction amounts must be finite and not negative."
            )
        if amount.currency != currency:
            raise CurrencyError("Invalid CashAmount currency.")

    def _get_amount(self, account: CashAccount | None) -> CashAmount:
        del account  # unused
        if self._type == SecurityTransactionType.BUY:
            return self._amount_negative
        return self._amount

    def _get_shares(self, account: SecurityAccount | None) -> Decimal:
        if self._type == SecurityTransactionType.BUY:
            return self._shares
        if self._type == SecurityTransactionType.SELL:
            return -self._shares
        if account is None:
            return self._shares
        return Decimal(0)  # for SecurityTransactionType.DIVIDEND


class SecurityTransfer(SecurityRelatedTransaction):
    __slots__ = ("_recipient", "_sender")
    _sender: SecurityAccount
    _recipient: SecurityAccount

    def __init__(
        self,
        description: str,
        datetime_: datetime,
        security: Security,
        shares: Decimal | int | str,
        sender: SecurityAccount,
        recipient: SecurityAccount,
        uuid: UUID | None = None,
    ) -> None:
        super().__init__()
        if uuid is not None:
            self._uuid = uuid
        self.set_attributes(
            description=description,
            datetime_=datetime_,
            security=security,
            shares=shares,
            sender=sender,
            recipient=recipient,
        )

    @property
    def sender(self) -> SecurityAccount:
        return self._sender

    @property
    def recipient(self) -> SecurityAccount:
        return self._recipient

    def __repr__(self) -> str:
        return (
            f"SecurityTransfer(security='{self._security.symbol}', "
            f"shares={self._shares}, "
            f"from='{self._sender.name}', "
            f"to='{self._recipient.name}', "
            f"{self._datetime.strftime('%Y-%m-%d')})"
        )

    def is_account_related(self, account: Account) -> bool:
        return account in {self._sender, self._recipient}

    def is_accounts_related(self, accounts: Collection[Account]) -> bool:
        return self._sender in accounts or self._recipient in accounts

    def prepare_for_deletion(self) -> None:
        self._sender.remove_transaction(self)
        self._recipient.remove_transaction(self)

    def serialize(self) -> dict[str, Any]:
        return {
            "datatype": "SecurityTransfer",
            "description": self._description,
            "datetime": self._datetime.replace(microsecond=0).isoformat(),
            "security_name": self._security.name,
            "shares": str(self._shares),
            "sender_path": self._sender.path,
            "recipient_path": self._recipient.path,
            "tag_names": sorted(tag.name for tag in self._tags),
            "datetime_created": self._datetime_created.isoformat(),
            "uuid": str(self._uuid),
        }

    @staticmethod
    def deserialize(
        data: dict[str, Any],
        accounts: dict[str, Account],
        securities: dict[str, Security],
        tags: dict[str, Attribute],
    ) -> SecurityTransfer:
        description = data["description"]
        datetime_ = datetime.fromisoformat(data["datetime"])
        if datetime_.tzinfo is None:
            datetime_ = datetime_.replace(tzinfo=user_settings.settings.time_zone)

        shares = Decimal(data["shares"])
        security = securities[data["security_name"]]
        sender = accounts[data["sender_path"]]
        if not isinstance(sender, SecurityAccount):
            raise TypeError(
                f"Account '{sender.name}' is not a SecurityAccount. "
                "Cannot deserialize SecurityTransfer."
            )
        recipient = accounts[data["recipient_path"]]
        if not isinstance(recipient, SecurityAccount):
            raise TypeError(
                f"Account '{recipient.name}' is not a SecurityAccount. "
                "Cannot deserialize SecurityTransfer."
            )

        obj = SecurityTransfer(
            description=description,
            datetime_=datetime_,
            security=security,
            shares=shares,
            sender=sender,
            recipient=recipient,
            uuid=UUID(data["uuid"]),
        )
        obj._datetime_created = datetime.fromisoformat(data["datetime_created"])
        obj.add_tags([tags[name] for name in data.get("tag_names", ())])
        return obj

    def set_attributes(
        self,
        *,
        description: str | None = None,
        datetime_: datetime | None = None,
        security: Security | None = None,
        shares: Decimal | int | str | None = None,
        sender: SecurityAccount | None = None,
        recipient: SecurityAccount | None = None,
    ) -> None:
        state = self.validate_attributes(
            description=description,
            datetime_=datetime_,
            security=security,
            shares=shares,
            sender=sender,
            recipient=recipient,
        )
        self.apply_state(state)

    def validate_attributes(
        self,
        *,
        description: str | None = None,
        datetime_: datetime | None = None,
        security: Security | None = None,
        shares: int | Decimal | str | None = None,
        sender: SecurityAccount | None = None,
        recipient: SecurityAccount | None = None,
    ) -> _SecurityTransferState:
        """Returns the state resulting from the provided attributes if they are all
        valid. Parameters set to None keep their value."""

        if description is None:
            description = self._description
        if datetime_ is None:
            datetime_ = self._datetime
        if security is None:
            security = self._security
        if shares is None:
            shares = self._shares
        if sender is None:
            sender = self._sender
        if recipient is None:
            recipient = self._recipient

        self._validate_description(description)
        self._validate_datetime(datetime_)
        self._validate_security(security)
        self._validate_shares(shares, security.shares_decimals)
        self._validate_accounts(sender, recipient)
        return _SecurityTransferState(
            description=description,
            datetime_=datetime_,
            security=security,
            shares=Decimal(shares).normalize(),
            sender=sender,
            recipient=recipient,
        )

    def apply_state(self, state: _SecurityTransferState) -> None:
        """Sets a state returned by validate_attributes of this object. The object
        must not be changed between the two calls."""

        values_changed = hasattr(self, "_security") and (
            self._security != state.security or self._shares != state.shares
        )
        datetime_changed = self._set_common_attributes(
            description=state.description,
            datetime_=state.datetime_,
        )
        self._security = state.security
        self._shares = state.shares

        with self._reassigning_accounts(
            (getattr(self, "_sender", None), state.sender),
            (getattr(self, "_recipient", None), state.recipient),
            update=datetime_changed or values_changed,
        ):
            self._sender = state.sender
            self._recipient = state.recipient

    def _validate_accounts(
        self, sender: SecurityAccount, recipient: SecurityAccount
    ) -> None:
        if not isinstance(sender, SecurityAccount):
            raise TypeError("SecurityTransfer.sender must be a SecurityAccount.")
        if not isinstance(recipient, SecurityAccount):
            raise TypeError("SecurityTransfer.recipient must be a SecurityAccount.")
        if sender == recipient:
            raise TransferSameAccountError(
                "SecurityTransaction sender and recipient must be different "
                "SecurityAccounts."
            )

    def _get_shares(self, account: SecurityAccount | None) -> Decimal:
        if account == self._sender:
            return -self._shares
        return self._shares
