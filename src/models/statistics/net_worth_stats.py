from dataclasses import dataclass
from datetime import date, timedelta
from enum import Enum, auto
from typing import Self
lazy from collections.abc import Collection

from src.models.model_objects.cash_objects import CashAccount
lazy from src.models.base_classes.account import Account
lazy from src.models.model_objects.currency_objects import CashAmount, Currency
lazy from src.models.model_objects.security_objects import Security, SecurityAccount


class AssetType(Enum):
    CURRENCY = auto()
    SECURITY = auto()
    ACCOUNT = auto()


@dataclass
class AssetStats:
    name: str
    amount_base: CashAmount
    amount_native: CashAmount | None
    asset_type: AssetType
    children: list[Self]
    parent: Self | None

    def __repr__(self) -> str:
        return f"AssetStats({self.name}, {self.amount_base.to_str_normalized()})"

    @property
    def path(self) -> str:
        if self.parent is None:
            return self.name
        return self.parent.path + "/" + self.name

    @property
    def short_name(self) -> str | None:
        if hasattr(self, "_short_name"):
            return self._short_name
        return None

    def set_short_name(self, short_name: str) -> None:
        self._short_name = short_name


def calculate_asset_stats(
    accounts: Collection[Account], base_currency: Currency
) -> tuple[AssetStats, ...]:
    """Returns root AssetStats only."""

    currencies = AssetStats(
        name="Currencies",
        amount_base=base_currency.zero_amount,
        amount_native=None,
        asset_type=AssetType.CURRENCY,
        children=[],
        parent=None,
    )
    securities = AssetStats(
        name="Securities",
        amount_base=base_currency.zero_amount,
        amount_native=None,
        asset_type=AssetType.SECURITY,
        children=[],
        parent=None,
    )
    # separate dictionaries, because a type and a security can have the same name
    stats_by_currency: dict[Currency, AssetStats] = {}
    stats_by_type: dict[str, AssetStats] = {}
    stats_by_security: dict[Security, AssetStats] = {}

    cash_accounts = [
        account for account in accounts if isinstance(account, CashAccount)
    ]
    security_accounts = [
        account for account in accounts if isinstance(account, SecurityAccount)
    ]

    for account in cash_accounts:
        currency = account.currency

        amount_native = account.get_balance(currency)
        if amount_native.value_rounded == 0:
            continue
        amount_base = account.get_balance(base_currency)
        amount_native_account = (
            amount_native if amount_native.currency != base_currency else None
        )

        account_stats = AssetStats(
            name=account.path,
            amount_base=amount_base,
            amount_native=amount_native_account,
            asset_type=AssetType.ACCOUNT,
            children=[],
            parent=None,
        )

        if currency not in stats_by_currency:
            stats_by_currency[currency] = AssetStats(
                name=currency.code,
                amount_base=base_currency.zero_amount,
                amount_native=currency.zero_amount
                if currency != base_currency
                else None,
                asset_type=AssetType.CURRENCY,
                children=[],
                parent=currencies,
            )
            currencies.children.append(stats_by_currency[currency])

        stats_by_currency[currency].amount_base += amount_base
        if amount_native.currency != base_currency:
            stats_by_currency[currency].amount_native += amount_native
        stats_by_currency[currency].children.append(account_stats)
        account_stats.parent = stats_by_currency[currency]

        currencies.amount_base += amount_base

    for account in security_accounts:
        for security, shares in account.securities.items():
            if shares == 0:
                continue
            amount_native = shares * security.price
            amount_base = shares * security.price.convert(base_currency)
            amount_native_account = (
                amount_native if amount_native.currency != base_currency else None
            )

            account_stats = AssetStats(
                name=account.path,
                amount_base=amount_base,
                amount_native=amount_native_account,
                asset_type=AssetType.ACCOUNT,
                children=[],
                parent=None,
            )

            if security.type_ not in stats_by_type:
                stats_by_type[security.type_] = AssetStats(
                    name=security.type_,
                    amount_base=base_currency.zero_amount,
                    amount_native=None,
                    asset_type=AssetType.SECURITY,
                    children=[],
                    parent=securities,
                )
                securities.children.append(stats_by_type[security.type_])
            stats_by_type[security.type_].amount_base += amount_base

            if security not in stats_by_security:
                stats_by_security[security] = AssetStats(
                    name=security.name,
                    amount_base=base_currency.zero_amount,
                    amount_native=security.currency.zero_amount
                    if security.currency != base_currency
                    else None,
                    asset_type=AssetType.SECURITY,
                    children=[],
                    parent=stats_by_type[security.type_],
                )
                if security.symbol:
                    stats_by_security[security].set_short_name(security.symbol)
                stats_by_type[security.type_].children.append(
                    stats_by_security[security]
                )
            stats_by_security[security].children.append(account_stats)
            account_stats.parent = stats_by_security[security]
            stats_by_security[security].amount_base += amount_base
            if security.currency != base_currency:
                stats_by_security[security].amount_native += amount_native
            securities.amount_base += amount_base

    return (currencies, securities)


def calculate_net_worth_over_time(
    accounts: Collection[Account],
    base_currency: Currency,
    date_start: date,
    date_end: date,
) -> tuple[tuple[date, CashAmount], ...]:
    data: list[tuple[date, CashAmount]] = []

    current_date = date_start
    while current_date <= date_end:
        net_worth = base_currency.zero_amount
        for account in accounts:
            net_worth += account.get_balance(base_currency, current_date)
        if len(data) == 0 or net_worth != data[-1][1] or current_date == date_end:
            data.append((current_date, net_worth))  # Always include the end date
        current_date += timedelta(days=1)
    return tuple(data)
