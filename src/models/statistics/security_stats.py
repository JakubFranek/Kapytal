from abc import ABC, abstractmethod
from datetime import date, datetime
from decimal import Decimal
lazy from collections.abc import Collection

from pyxirr import InvalidPaymentsError, xirr
from src.models.model_objects.currency_objects import (
    CashAmount,
    ConversionFactorNotFoundError,
    Currency,
)
from src.models.model_objects.security_objects import (
    Security,
    SecurityAccount,
    SecurityRelatedTransaction,
    SecurityTransaction,
    SecurityTransactionType,
    SecurityTransfer,
    SharesType,
)
from src.models.user_settings import user_settings


class SecurityStatsItem(ABC):
    @property
    @abstractmethod
    def name(self) -> str: ...  # pragma: no cover

    @property
    @abstractmethod
    def is_base(self) -> bool: ...  # pragma: no cover


class SecurityStatsData:
    def __init__(
        self,
        securities: Collection[Security],
        accounts: Collection[SecurityAccount],
        base_currency: Currency,
    ) -> None:
        self.securities = tuple(securities)
        self.accounts = frozenset(accounts)
        self.base_currency = base_currency

        _security_stats: list[SecurityStats] = []
        for security in self.securities:
            stats = SecurityStats(security, accounts, base_currency)
            _security_stats.append(stats)

        _security_stats_by_type: dict[str, list[SecurityStats]] = {}
        for stats in _security_stats:
            if stats.security.type_ not in _security_stats_by_type:
                _security_stats_by_type[stats.security.type_] = []
            _security_stats_by_type[stats.security.type_].append(stats)

        _total_security_stats_by_type: list[TotalSecurityStats] = []
        for type_, security_stats in _security_stats_by_type.items():
            stats = TotalSecurityStats(type_, security_stats, base_currency)
            _total_security_stats_by_type.append(stats)
            for security_stats_ in security_stats:
                security_stats_.set_parent(stats)

        self.total_stats = TotalSecurityStats("Total", _security_stats, base_currency)

        self.stats: tuple[TotalSecurityStats, ...] = (
            *_total_security_stats_by_type,
            self.total_stats,
        )

    def __repr__(self) -> str:
        return f"SecurityStatsData(len={len(self.stats) - 1})"


class SecurityStats(SecurityStatsItem):
    def __init__(
        self,
        security: Security,
        accounts: Collection[SecurityAccount],
        base_currency: Currency,
    ) -> None:
        self.security = security
        self.accounts = frozenset(
            account for account in accounts if security in account.related_securities
        )
        self.base_currency = base_currency
        self.parent = None

        _account_stats: list[SecurityAccountStats] = []
        _transactions: set[SecurityRelatedTransaction] = set()
        for account in self.accounts:
            stats = SecurityAccountStats(security, account, base_currency, parent=self)
            _account_stats.append(stats)
            _transactions.update(stats.transactions)
        self.account_stats = tuple(_account_stats)
        self.transactions = frozenset(_transactions)

        self._name = security.name

        self.shares_owned = sum(
            (stats.shares_owned for stats in self.account_stats), start=Decimal(0)
        )
        self.shares_bought = sum(
            (stats.shares_bought for stats in self.account_stats), start=Decimal(0)
        )
        self.shares_sold = sum(
            (stats.shares_sold for stats in self.account_stats), start=Decimal(0)
        )
        self.shares_transferred = Decimal(0)
        self.shares_paid_dividend = sum(
            (stats.shares_paid_dividend for stats in self.account_stats),
            start=Decimal(0),
        )

        self.price_market_native = security.price
        self.price_market_base = _safe_convert(security.price, base_currency)

        # account averages cannot be used, as they include transferred shares
        self.price_avg_buy_native = _calculate_average_buy_price(
            self.transactions, security.currency
        )
        self.price_avg_buy_base = _calculate_average_buy_price(
            self.transactions, base_currency
        )
        self.price_avg_sell_native = _average_of_sum_of_attribute_products(
            "price_avg_sell_native",
            "shares_sold",
            self.shares_sold,
            self.account_stats,
            security.currency,
        )
        self.price_avg_sell_base = _average_of_sum_of_attribute_products(
            "price_avg_sell_base",
            "shares_sold",
            self.shares_sold,
            self.account_stats,
            base_currency,
        )
        self.amount_avg_dividend_native = _average_of_sum_of_attribute_products(
            "amount_avg_dividend_native",
            "shares_paid_dividend",
            self.shares_paid_dividend,
            self.account_stats,
            security.currency,
        )
        self.amount_avg_dividend_base = _average_of_sum_of_attribute_products(
            "amount_avg_dividend_base",
            "shares_paid_dividend",
            self.shares_paid_dividend,
            self.account_stats,
            base_currency,
        )

        self.value_current_native = self.price_market_native * self.shares_owned
        self.value_current_base = self.price_market_base * self.shares_owned
        self.value_sold_native = self.price_avg_sell_native * self.shares_sold
        self.value_sold_base = self.price_avg_sell_base * self.shares_sold
        self.value_bought_native = _zero_if_nan(
            self.price_avg_buy_native * self.shares_bought
        )
        self.value_bought_base = _zero_if_nan(
            self.price_avg_buy_base * self.shares_bought
        )
        self.value_dividend_native = (
            self.amount_avg_dividend_native * self.shares_paid_dividend
        )
        self.value_dividend_base = (
            self.amount_avg_dividend_base * self.shares_paid_dividend
        )

        self.cost_basis_unrealized_native = _zero_if_nan(
            self.shares_owned * self.price_avg_buy_native
        )
        self.cost_basis_unrealized_base = _zero_if_nan(
            self.shares_owned * self.price_avg_buy_base
        )
        self.cost_basis_realized_native = _zero_if_nan(
            self.shares_sold * self.price_avg_buy_native
        )
        self.cost_basis_realized_base = _zero_if_nan(
            self.shares_sold * self.price_avg_buy_base
        )
        self.cost_basis_dividend_native = _zero_if_nan(
            self.shares_bought * self.price_avg_buy_native
        )
        self.cost_basis_dividend_base = _zero_if_nan(
            self.shares_bought * self.price_avg_buy_base
        )

        self.gain_unrealized_native = _zero_if_nan(
            self.shares_owned * (self.price_market_native - self.price_avg_buy_native)
        )
        self.gain_unrealized_base = _zero_if_nan(
            self.shares_owned * (self.price_market_base - self.price_avg_buy_base)
        )
        self.return_pct_unrealized_native = _calculate_return_percentage(
            nom=self.gain_unrealized_native,
            denom=self.cost_basis_unrealized_native,
        )
        self.return_pct_unrealized_base = _calculate_return_percentage(
            nom=self.gain_unrealized_base,
            denom=self.cost_basis_unrealized_base,
        )

        self.gain_realized_native = _zero_if_nan(
            self.shares_sold * (self.price_avg_sell_native - self.price_avg_buy_native)
            + self.value_dividend_native
        )
        self.gain_realized_base = _zero_if_nan(
            self.shares_sold * (self.price_avg_sell_base - self.price_avg_buy_base)
            + self.value_dividend_base
        )
        self.return_pct_realized_native = _calculate_return_percentage(
            nom=self.shares_sold
            * (self.price_avg_sell_native - self.price_avg_buy_native),
            denom=self.cost_basis_realized_native,
        ) + _calculate_return_percentage(
            nom=self.value_dividend_native,
            denom=self.cost_basis_dividend_native,
        )
        self.return_pct_realized_base = _calculate_return_percentage(
            nom=self.shares_sold * (self.price_avg_sell_base - self.price_avg_buy_base),
            denom=self.cost_basis_realized_base,
        ) + _calculate_return_percentage(
            nom=self.value_dividend_base,
            denom=self.cost_basis_dividend_base,
        )

        self.gain_total_native = self.gain_unrealized_native + self.gain_realized_native
        self.gain_total_base = self.gain_unrealized_base + self.gain_realized_base
        self.gain_per_share_total_native = _safe_division(
            self.gain_total_native, self.shares_bought
        )
        self.gain_per_share_total_base = _safe_division(
            self.gain_total_base, self.shares_bought
        )
        self.gain_total_currency = self.gain_total_base - _safe_convert(
            self.gain_total_native, base_currency
        )
        self.return_pct_total_native = _calculate_return_percentage(
            nom=self.gain_total_native,
            denom=self.value_bought_native,
        )
        self.return_pct_total_base = _calculate_return_percentage(
            nom=self.gain_total_base,
            denom=self.value_bought_base,
        )

        self.irr_pct_total_native = 100 * calculate_irr(security, self.accounts)
        self.irr_pct_total_base = 100 * calculate_irr(
            security, self.accounts, base_currency
        )

    def __repr__(self) -> str:
        return f"SecurityStats('{self.name}')"

    @property
    def name(self) -> str:
        return self._name

    @property
    def is_base(self) -> bool:
        return self.security.currency == self.base_currency

    def set_parent(self, parent: TotalSecurityStats) -> None:
        self.parent = parent


class SecurityAccountStats(SecurityStatsItem):
    def __init__(
        self,
        security: Security,
        account: SecurityAccount,
        base_currency: Currency,
        parent: SecurityStats,
    ) -> None:
        self.parent = parent
        self.security = security
        self.account = account
        self.base_currency = base_currency

        self.transactions = frozenset(
            t for t in account.transactions if t.security == security
        )

        self._name = account.path

        self.shares_owned = account.securities.get(security, Decimal(0))
        self.shares_bought = account.get_shares(security, SharesType.BOUGHT)
        self.shares_sold = account.get_shares(security, SharesType.SOLD)
        self.shares_transferred = account.get_shares(security, SharesType.TRANSFERRED)
        self.shares_paid_dividend = account.get_shares(
            security, SharesType.PAID_DIVIDEND
        )

        self.price_market_native = security.price
        self.price_market_base = _safe_convert(security.price, base_currency)
        self.price_avg_buy_native = account.get_average_amount_per_share(
            security, type_=SecurityTransactionType.BUY
        )
        self.price_avg_buy_base = account.get_average_amount_per_share(
            security, currency=base_currency, type_=SecurityTransactionType.BUY
        )
        self.price_avg_sell_native = account.get_average_amount_per_share(
            security, type_=SecurityTransactionType.SELL
        )
        self.price_avg_sell_base = account.get_average_amount_per_share(
            security, currency=base_currency, type_=SecurityTransactionType.SELL
        )
        self.amount_avg_dividend_native = account.get_average_amount_per_share(
            security, type_=SecurityTransactionType.DIVIDEND
        )
        self.amount_avg_dividend_base = account.get_average_amount_per_share(
            security, currency=base_currency, type_=SecurityTransactionType.DIVIDEND
        )
        if self.price_avg_sell_native.is_nan():
            self.price_avg_sell_native = security.currency.zero_amount
            self.price_avg_sell_base = base_currency.zero_amount
        if self.amount_avg_dividend_native.is_nan():
            self.amount_avg_dividend_native = security.currency.zero_amount
            self.amount_avg_dividend_base = base_currency.zero_amount

        self.value_current_native = self.shares_owned * self.price_market_native
        self.value_current_base = _safe_convert(
            self.value_current_native, base_currency
        )
        self.value_sold_native = self.shares_sold * self.price_avg_sell_native
        self.value_sold_base = self.shares_sold * self.price_avg_sell_base
        self.value_bought_native = _zero_if_nan(
            self.shares_bought * self.price_avg_buy_native
        )
        self.value_bought_base = _zero_if_nan(
            self.shares_bought * self.price_avg_buy_base
        )
        self.value_dividend_native = (
            self.shares_paid_dividend * self.amount_avg_dividend_native
        )
        self.value_dividend_base = (
            self.shares_paid_dividend * self.amount_avg_dividend_base
        )

        self.cost_basis_unrealized_native = (
            self.shares_owned * self.price_avg_buy_native
        )
        self.cost_basis_unrealized_base = self.shares_owned * self.price_avg_buy_base
        self.cost_basis_realized_native = self.shares_sold * self.price_avg_buy_native
        self.cost_basis_realized_base = self.shares_sold * self.price_avg_buy_base
        self.cost_basis_dividend_native = self.shares_bought * self.price_avg_buy_native
        self.cost_basis_dividend_base = self.shares_bought * self.price_avg_buy_base
        self.cost_basis_total_native = (
            self.cost_basis_unrealized_native + self.cost_basis_realized_native
        )
        self.cost_basis_total_base = (
            self.cost_basis_unrealized_base + self.cost_basis_realized_base
        )

        self.gain_unrealized_native = _zero_if_nan(
            self.shares_owned * (self.price_market_native - self.price_avg_buy_native)
        )
        self.gain_unrealized_base = _zero_if_nan(
            self.shares_owned * (self.price_market_base - self.price_avg_buy_base)
        )
        self.return_pct_unrealized_native = _calculate_return_percentage(
            nom=self.gain_unrealized_native,
            denom=self.cost_basis_unrealized_native,
        )
        self.return_pct_unrealized_base = _calculate_return_percentage(
            nom=self.gain_unrealized_base,
            denom=self.cost_basis_unrealized_base,
        )

        self.gain_realized_native = _zero_if_nan(
            self.shares_sold * (self.price_avg_sell_native - self.price_avg_buy_native)
            + self.value_dividend_native
        )
        self.gain_realized_base = _zero_if_nan(
            self.shares_sold * (self.price_avg_sell_base - self.price_avg_buy_base)
            + self.value_dividend_base
        )
        self.return_pct_realized_native = _calculate_return_percentage(
            nom=self.shares_sold
            * (self.price_avg_sell_native - self.price_avg_buy_native),
            denom=self.cost_basis_realized_native,
        ) + _calculate_return_percentage(
            nom=self.value_dividend_native,
            denom=self.cost_basis_dividend_native,
        )
        self.return_pct_realized_base = _calculate_return_percentage(
            nom=self.shares_sold * (self.price_avg_sell_base - self.price_avg_buy_base),
            denom=self.cost_basis_realized_base,
        ) + _calculate_return_percentage(
            nom=self.value_dividend_base,
            denom=self.cost_basis_dividend_base,
        )

        self.gain_total_native = self.gain_unrealized_native + self.gain_realized_native
        self.gain_total_base = self.gain_unrealized_base + self.gain_realized_base
        self.gain_per_share_total_native = _safe_division(
            self.gain_total_native, self.shares_bought
        )
        self.gain_per_share_total_base = _safe_division(
            self.gain_total_base, self.shares_bought
        )
        self.gain_total_currency = self.gain_total_base - _safe_convert(
            self.gain_total_native, base_currency
        )
        self.return_pct_total_native = _calculate_return_percentage(
            nom=self.gain_total_native,
            denom=self.cost_basis_total_native,
        )
        self.return_pct_total_base = _calculate_return_percentage(
            nom=self.gain_total_base,
            denom=self.cost_basis_total_base,
        )

        self.irr_pct_total_native = 100 * calculate_irr(security, [account])
        self.irr_pct_total_base = 100 * calculate_irr(
            security, [account], base_currency
        )

    def __repr__(self) -> str:
        return f"SecurityAccountStats('{self.security.name}', '{self.name}')"

    @property
    def name(self) -> str:
        return self._name

    @property
    def is_base(self) -> bool:
        return self.security.currency == self.base_currency


class TotalSecurityStats(SecurityStatsItem):
    def __init__(
        self,
        name: str,
        security_stats: Collection[SecurityStats],
        base_currency: Currency | None,
    ) -> None:
        self._name = name
        self.security_stats = tuple(security_stats)

        _accounts: set[SecurityAccount] = set()
        _transactions: set[SecurityRelatedTransaction] = set()
        for stats in security_stats:
            _accounts.update(stats.accounts)
            _transactions.update(stats.transactions)
        self.transactions = frozenset(_transactions)

        self.base_currency = base_currency

        _securities = {stat.security for stat in security_stats}
        _currencies = {security.currency for security in _securities}

        if len(_currencies) == 1 and base_currency not in _currencies:
            single_native_currency = next(iter(_currencies))
        else:
            single_native_currency = None

        self._is_base = single_native_currency is None

        self.value_current_native = _sum_attribute(
            "value_current_native", security_stats, single_native_currency
        )
        self.value_current_base = _sum_attribute(
            "value_current_base", security_stats, base_currency
        )
        self.value_bought_native = _sum_attribute(
            "value_bought_native", security_stats, single_native_currency
        )
        self.value_bought_base = _sum_attribute(
            "value_bought_base", security_stats, base_currency
        )
        self.value_sold_native = _sum_attribute(
            "value_sold_native", security_stats, single_native_currency
        )
        self.value_sold_base = _sum_attribute(
            "value_sold_base", security_stats, base_currency
        )
        self.value_dividend_native = _sum_attribute(
            "value_dividend_native", security_stats, single_native_currency
        )
        self.value_dividend_base = _sum_attribute(
            "value_dividend_base", security_stats, base_currency
        )

        self.cost_basis_unrealized_native = _sum_attribute(
            "cost_basis_unrealized_native", security_stats, single_native_currency
        )
        self.cost_basis_unrealized_base = _sum_attribute(
            "cost_basis_unrealized_base", security_stats, base_currency
        )
        self.cost_basis_realized_native = _sum_attribute(
            "cost_basis_realized_native", security_stats, single_native_currency
        )
        self.cost_basis_realized_base = _sum_attribute(
            "cost_basis_realized_base", security_stats, base_currency
        )

        self.gain_unrealized_native = _sum_attribute(
            "gain_unrealized_native", security_stats, single_native_currency
        )
        self.gain_unrealized_base = _sum_attribute(
            "gain_unrealized_base", security_stats, base_currency
        )
        self.return_pct_unrealized_native = _calculate_return_percentage(
            nom=self.gain_unrealized_native,
            denom=self.cost_basis_unrealized_native,
        )
        self.return_pct_unrealized_base = _calculate_return_percentage(
            nom=self.gain_unrealized_base,
            denom=self.cost_basis_unrealized_base,
        )

        self.gain_realized_native = _sum_attribute(
            "gain_realized_native", security_stats, single_native_currency
        )
        self.gain_realized_base = _sum_attribute(
            "gain_realized_base", security_stats, base_currency
        )
        self.return_pct_realized_native = _calculate_return_percentage(
            nom=self.gain_realized_native,
            denom=self.cost_basis_realized_native,
        )
        self.return_pct_realized_base = _calculate_return_percentage(
            nom=self.gain_realized_base,
            denom=self.cost_basis_realized_base,
        )

        self.gain_total_native = (
            self.gain_unrealized_native + self.gain_realized_native
            if self.gain_unrealized_native is not None
            and self.gain_realized_native is not None
            else None
        )
        self.gain_total_base = (
            self.gain_unrealized_base + self.gain_realized_base
            if (
                self.gain_unrealized_base is not None
                and self.gain_realized_base is not None
            )
            else None
        )
        self.gain_total_currency = _sum_attribute(
            "gain_total_currency", security_stats, base_currency
        )
        self.return_pct_total_native = _calculate_return_percentage(
            nom=(self.gain_realized_native, self.gain_unrealized_native),
            denom=(self.cost_basis_realized_native, self.cost_basis_unrealized_native),
        )
        self.return_pct_total_base = _calculate_return_percentage(
            nom=(self.gain_realized_base, self.gain_unrealized_base),
            denom=(self.cost_basis_realized_base, self.cost_basis_unrealized_base),
        )

        self.irr_pct_total_native = 100 * calculate_total_irr(
            _accounts, single_native_currency, _securities
        )
        self.irr_pct_total_base = 100 * calculate_total_irr(
            _accounts, base_currency, _securities
        )

    def __repr__(self) -> str:
        return f"TotalSecurityStats(name={self.name})"

    @property
    def name(self) -> str:
        return self._name

    @property
    def is_base(self) -> bool:
        return self._is_base


def calculate_irr(
    security: Security,
    accounts: Collection[SecurityAccount],
    currency: Currency | None = None,
) -> Decimal:
    # 'transactions' is first created as a set to remove duplicates
    # (as SecurityTransfers can relate to multiple accounts)
    _accounts = frozenset(accounts)
    transactions = {
        transaction
        for account in _accounts
        for transaction in account.transactions
        if transaction.security == security
        and isinstance(transaction, SecurityTransaction | SecurityTransfer)
    }
    transactions = sorted(transactions, key=lambda t: t.datetime_)

    if len(transactions) == 0:
        return Decimal("NaN")

    currency = currency or security.currency

    dates: list[date] = []
    cashflows: list[Decimal] = []
    for transaction in transactions:
        _date = transaction.date_
        _datetime = transaction.datetime_

        if isinstance(transaction, SecurityTransaction):
            amount = _safe_convert(
                transaction.get_amount(transaction.cash_account), currency, _date
            ).value_normalized
        else:
            if transaction.sender in _accounts and transaction.recipient in _accounts:
                continue
            avg_price = transaction.sender.get_average_amount_per_share(
                security, _datetime, currency
            )
            amount = avg_price.value_normalized * transaction.shares
            if transaction.recipient in _accounts:
                amount = -amount

        if len(dates) > 0 and _date == dates[-1]:
            cashflows[-1] += amount
        else:
            dates.append(_date)
            cashflows.append(amount)

    if len(dates) == 0:
        return Decimal("NaN")

    # add last fictitious outflow as if all investment was liquidated
    sell_all_amount = Decimal(0)
    price = _safe_convert(security.price, currency)
    for account in _accounts:
        sell_all_amount += account.securities.get(security, 0) * price.value_normalized

    return _calculate_irr(dates, cashflows, sell_all_amount)


def calculate_total_irr(
    accounts: Collection[SecurityAccount],
    currency: Currency | None,
    securities: Collection[Security] | None = None,  # all if None
) -> Decimal:
    """All accounts which are related to the securities must be provided."""

    accounts = frozenset(accounts)

    if currency is None:
        return Decimal("NaN")

    # 'transactions' is first created as a set to remove duplicates
    # (as SecurityTransfers can relate to multiple accounts)
    transactions = {
        transaction
        for account in accounts
        for transaction in account.transactions
        if isinstance(transaction, SecurityTransaction | SecurityTransfer)
        and (securities is None or transaction.security in securities)
    }
    transactions = sorted(transactions, key=lambda t: t.datetime_)

    if len(transactions) == 0:
        return Decimal("NaN")

    dates: list[date] = []
    cashflows: list[Decimal] = []
    for transaction in transactions:
        _date = transaction.date_

        if isinstance(transaction, SecurityTransaction):
            amount = _safe_convert(
                transaction.get_amount(transaction.cash_account), currency, _date
            ).value_normalized
        else:
            # SecurityTransfers can be ignored as they do not affect performance
            continue

        if len(dates) > 0 and _date == dates[-1]:
            cashflows[-1] += amount
        else:
            dates.append(_date)
            cashflows.append(amount)

    if len(dates) == 0:
        return Decimal("NaN")

    # add last fictitious outflow as if all investment was liquidated
    sell_all_amount = currency.zero_amount
    for account in accounts:
        for security, shares in account.securities.items():
            if securities is not None and security not in securities:
                continue
            if shares == 0:
                continue  # the price can be unknown (NaN)
            sell_all_amount += shares * _safe_convert(security.price, currency)
    sell_all_amount = sell_all_amount.value_normalized
    return _calculate_irr(dates, cashflows, sell_all_amount)


def _calculate_irr(
    dates: list[date], cashflows: list[Decimal], sell_all_amount: Decimal
) -> Decimal:
    if sell_all_amount.is_nan():
        return Decimal("NaN")

    today = datetime.now(user_settings.settings.time_zone).date()
    if today > dates[-1]:
        dates.append(today)
        cashflows.append(sell_all_amount)
    elif today == dates[-1]:
        cashflows[-1] += sell_all_amount
    else:
        return Decimal("NaN")  # future prices are unknown

    try:
        irr = xirr(dates, cashflows)
    except InvalidPaymentsError:  # pragma: no cover
        return Decimal("NaN")

    if irr is None:  # solution not found
        return Decimal("NaN")  # pragma: no cover
    return Decimal(irr)


def _calculate_return_percentage(
    nom: CashAmount | Collection[CashAmount | None] | None,
    denom: CashAmount | Collection[CashAmount | None] | None,
) -> Decimal:
    if nom is None:
        return Decimal(0)
    if isinstance(nom, CashAmount):
        _nominator = nom
    else:
        _nom = [n for n in nom if n is not None]
        if not _nom or len(_nom) != len(nom):
            return Decimal(0)
        _nominator: CashAmount = sum(_nom, start=_nom[0].currency.zero_amount)
        if _nominator.value_normalized == 0:
            return Decimal(0)

    if denom is None:
        return Decimal(0)
    if isinstance(denom, CashAmount):
        if denom.value_normalized == 0:
            return Decimal(0)
        _denominator = denom
    else:
        _denom = [d for d in denom if isinstance(d, CashAmount)]
        if not _denom or len(_denom) != len(denom):
            return Decimal(0)
        _denominator: CashAmount = sum(_denom, start=_denom[0].currency.zero_amount)
        if _denominator.value_normalized == 0:
            return Decimal(0)

    _return = 100 * _nominator / _denominator

    return _return if not _return.is_nan() else Decimal(0)


def _sum_attribute(
    attr: str,
    items: Collection,
    currency: Currency | None,
) -> CashAmount | None:
    if currency is None:
        return None
    return sum((getattr(item, attr) for item in items), start=currency.zero_amount)


def _average_of_sum_of_attribute_products(
    attr1: str, attr2: str, denom: Decimal, items: Collection, currency: Currency
) -> CashAmount:
    _sum_of_products = sum(
        (getattr(item, attr1) * getattr(item, attr2) for item in items),
        start=currency.zero_amount,
    )

    if _sum_of_products.is_nan():
        return _sum_of_products
    if denom == 0:
        return currency.zero_amount
    return _sum_of_products / denom


def _calculate_average_buy_price(
    transactions: Collection[SecurityRelatedTransaction], currency: Currency
) -> CashAmount:
    total_shares = Decimal(0)
    total_price = currency.zero_amount
    for transaction in transactions:
        if (
            isinstance(transaction, SecurityTransaction)
            and transaction.type_ == SecurityTransactionType.BUY
        ):
            total_shares += transaction.shares
            total_price += transaction.shares * _safe_convert(
                transaction.amount_per_share, currency, transaction.date_
            )
    return _safe_division(total_price, total_shares)


def _zero_if_nan(value: CashAmount) -> CashAmount:
    if value.is_nan():
        return value.currency.zero_amount
    return value


def _safe_convert(
    value: CashAmount, currency: Currency, date_: date | None = None
) -> CashAmount:
    try:
        return value.convert(currency, date_)
    except ConversionFactorNotFoundError:
        return CashAmount("NaN", currency)


def _safe_division(nominator: CashAmount, denominator: Decimal) -> CashAmount:
    if denominator == 0:
        return nominator.currency.zero_amount
    return nominator / denominator
