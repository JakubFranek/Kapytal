from datetime import date, datetime
from decimal import Decimal

import pytest
from src.models.model_objects.attributes import CategoryType
from src.models.model_objects.cash_objects import CashTransactionType
from src.models.model_objects.currency_objects import CashAmount
from src.models.model_objects.security_objects import SecurityTransactionType
from src.models.record_keeper import RecordKeeper
from src.models.user_settings import user_settings
from tests.qt_fixtures import _icons, _isolated_events

__all__ = ["_icons", "_isolated_events"]


def _day(month: int, day: int) -> datetime:
    return datetime(2024, month, day, 12, tzinfo=user_settings.settings.time_zone)


@pytest.fixture
def record_keeper() -> RecordKeeper:
    """Contains all types of transactions, on fixed dates.

    1 EUR = 25 CZK, and 26 CZK from March. A share costs 12 EUR."""

    rk = RecordKeeper()
    rk.add_currency("CZK", 2)
    rk.add_currency("EUR", 2)
    rk.set_base_currency("CZK")
    rk.add_exchange_rate("EUR", "CZK")
    rate = rk.get_exchange_rate("EUR/CZK")
    rate.set_rate(date(2024, 1, 1), Decimal(25))
    rate.set_rate(date(2024, 3, 1), Decimal(26))
    rk.add_account_group("Bank")
    rk.add_cash_account("Bank/Crowns", "CZK", 1000, "")
    rk.add_cash_account("Bank/Euros", "EUR", 100, "")
    rk.add_security_account("Broker")
    rk.add_security_account("Broker 2")
    rk.add_security("World", "WRLD", "ETF", "EUR", 0)
    security = rk.get_security_by_name("World")
    security.set_price(date(2024, 2, 1), CashAmount(10, security.currency))
    security.set_price(date(2024, 3, 1), CashAmount(12, security.currency))
    rk.add_category("Food", CategoryType.EXPENSE)
    rk.add_category("Food/Groceries")
    rk.add_category("Food/Restaurants")
    rk.add_category("Salary", CategoryType.INCOME)

    rk.add_cash_transaction(
        "Wage",
        _day(1, 5),
        CashTransactionType.INCOME,
        "Bank/Crowns",
        "Employer",
        [("Salary", Decimal(10_000))],
        [],
    )
    rk.add_cash_transaction(
        "Food",
        _day(1, 10),
        CashTransactionType.EXPENSE,
        "Bank/Crowns",
        "Shop",
        [("Food/Groceries", Decimal(300)), ("Food/Restaurants", Decimal(200))],
        [("Shared", Decimal(250))],
    )
    rk.add_refund(
        "Bad food",
        _day(1, 20),
        next(t for t in rk.cash_transactions if t.description == "Food").uuid,
        "Bank/Crowns",
        "Shop",
        [("Food/Groceries", Decimal(100)), ("Food/Restaurants", Decimal(0))],
        [("Shared", Decimal(50))],
    )
    rk.add_cash_transfer(
        "Exchange", _day(2, 1), "Bank/Crowns", "Bank/Euros", 2500, 100, ["Trip"]
    )
    for day, type_, shares, price in (
        (5, SecurityTransactionType.BUY, 10, 10),
        (10, SecurityTransactionType.SELL, 2, 11),
        (15, SecurityTransactionType.DIVIDEND, 8, "0.5"),
    ):
        rk.add_security_transaction(
            type_.name.capitalize(),
            _day(2, day),
            type_,
            "World",
            shares,
            Decimal(price),
            "Broker",
            "Bank/Euros",
        )
    rk.add_security_transfer("Move", _day(2, 20), "World", 3, "Broker", "Broker 2")
    rk.add_cash_transaction(
        "Lunch",
        _day(3, 5),
        CashTransactionType.EXPENSE,
        "Bank/Euros",
        "Bistro",
        [("Food/Restaurants", Decimal(10))],
        [],
    )
    return rk


@pytest.fixture
def record_keeper_similar_groups() -> RecordKeeper:
    """The groups Bank, Old Bank and Savings with a cash and a security account."""

    rk = RecordKeeper()
    rk.add_currency("CZK", 2)
    for name in ("Bank", "Old Bank", "Savings"):
        rk.add_account_group(name)
        rk.add_cash_account(f"{name}/Cash", "CZK", 0, "")
        rk.add_security_account(f"{name}/Stocks")
    return rk
