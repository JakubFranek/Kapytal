from datetime import date, datetime, timedelta
from decimal import Decimal
from itertools import combinations
lazy from collections.abc import Collection

import pytest
from src.models.model_objects.attributes import CategoryType
from src.models.model_objects.cash_objects import CashTransactionType
from src.models.model_objects.currency_objects import CashAmount
from src.models.model_objects.security_objects import SecurityTransactionType
from src.models.record_keeper import RecordKeeper
from src.models.statistics.cashflow_stats import (
    CashFlowStats,
    PeriodType,
    calculate_cash_flow,
    calculate_periodic_cash_flow,
)
from src.models.user_settings import user_settings
lazy from src.models.base_classes.account import Account
lazy from src.models.base_classes.transaction import Transaction

START = date(2024, 1, 1)
END = date(2024, 1, 31)
ACCOUNTS = ("Bank", "Savings", "Broker", "Broker 2")


def _day(day: int, month: int = 1, year: int = 2024) -> datetime:
    return datetime(year, month, day, 12, tzinfo=user_settings.settings.time_zone)


def _create_record_keeper(code: str) -> RecordKeeper:
    """All accounts use the given currency. 1 EUR = 25 CZK."""

    rk = RecordKeeper()
    rk.add_currency("CZK", 2)
    rk.add_currency("EUR", 2)
    rk.set_base_currency("CZK")
    rk.add_exchange_rate("EUR", "CZK")
    rk.add_cash_account("Bank", code, 1000, "")
    rk.add_cash_account("Savings", code, 500, "")
    rk.add_security_account("Broker")
    rk.add_security_account("Broker 2")
    rk.add_security("Fund", "", "ETF", code, 0)
    _set_rate_and_price(rk, START - timedelta(days=100), 25, 10)
    rk.add_category("Salary", CategoryType.INCOME)
    rk.add_category("Food", CategoryType.EXPENSE)
    return rk


def _set_rate_and_price(rk: RecordKeeper, date_: date, rate: int, price: int) -> None:
    rk.get_exchange_rate("EUR/CZK").set_rate(date_, Decimal(rate))
    security = rk.securities[0]
    security.set_price(date_, CashAmount(price, security.currency))


def _add_cash(rk: RecordKeeper, datetime_: datetime, amount: int) -> None:
    """Adds an income to the Bank account, or an expense if the amount is negative."""

    income = amount > 0
    rk.add_cash_transaction(
        "",
        datetime_,
        CashTransactionType.INCOME if income else CashTransactionType.EXPENSE,
        "Bank",
        "Payee",
        [("Salary" if income else "Food", Decimal(abs(amount)))],
        (),
    )


def _add_trade(
    rk: RecordKeeper, day: int, type_: SecurityTransactionType, shares: int, price: int
) -> None:
    rk.add_security_transaction(
        "", _day(day), type_, "Fund", shares, price, "Broker", "Bank"
    )


@pytest.fixture(params=["CZK", "EUR"])
def record_keeper(request: pytest.FixtureRequest) -> RecordKeeper:
    """One transaction of each kind, in the base and in a foreign currency."""

    rk = _create_record_keeper(request.param)
    _add_cash(rk, _day(2), 800)
    _add_cash(rk, _day(3), -300)
    expense = rk.cash_transactions[-1]
    rk.add_refund(
        "",
        _day(4),
        expense.uuid,
        "Bank",
        "Payee",
        [("Food", Decimal(50))],
        (),
    )
    rk.add_cash_transfer("", _day(5), "Bank", "Savings", 200, 200)
    rk.add_cash_transfer("", _day(6), "Savings", "Bank", 40, 40)
    _add_trade(rk, 7, SecurityTransactionType.BUY, 30, 10)
    _add_trade(rk, 8, SecurityTransactionType.SELL, 5, 10)
    _add_trade(rk, 9, SecurityTransactionType.DIVIDEND, 25, 1)
    rk.add_security_transfer("", _day(10), "Fund", 10, "Broker", "Broker 2")
    rk.add_security_transfer("", _day(11), "Fund", 2, "Broker 2", "Broker")
    return rk


def _select(
    rk: RecordKeeper, names: Collection[str]
) -> tuple[list[Transaction], list[Account]]:
    accounts = [account for account in rk.accounts if account.path in names]
    transactions = [
        transaction
        for transaction in rk.transactions
        if any(transaction.is_account_related(account) for account in accounts)
    ]
    return transactions, accounts


def _calculate(rk: RecordKeeper, names: Collection[str]) -> CashFlowStats:
    transactions, accounts = _select(rk, names)
    return calculate_cash_flow(
        transactions, accounts, rk.get_currency("CZK"), START, END
    )


@pytest.mark.parametrize(
    ("names", "expected"),
    [
        # income, expenses, refunds, transfers in, transfers out, initial, securities
        (("Bank",), (800, 300, 50, 40 + 50 + 25, 200 + 300, 1000, 0)),
        (("Savings",), (0, 0, 0, 200, 40, 500, 0)),
        (("Broker",), (0, 0, 0, 300 + 20, 50 + 25 + 100, 0, 25)),
        (("Broker 2",), (0, 0, 0, 100, 20, 0, 0)),
        (("Bank", "Broker"), (800, 300, 50, 40 + 20, 200 + 100, 1000, 25)),
        (("Broker", "Broker 2"), (0, 0, 0, 300, 50 + 25, 0, 25)),
        (ACCOUNTS, (800, 300, 50, 0, 0, 1500, 25)),
    ],
)
def test_calculate_cash_flow(
    record_keeper: RecordKeeper, names: tuple[str, ...], expected: tuple[int, ...]
) -> None:
    """The flows of each account are correct. Only dividends are a gain here."""

    stats = _calculate(record_keeper, names)

    rate = 25 if record_keeper.cash_accounts[0].currency.code == "EUR" else 1
    actual = (
        stats.incomes.balance,
        stats.expenses.balance,
        stats.refunds.balance,
        stats.inward_transfers.balance,
        stats.outward_transfers.balance,
        stats.initial_balances,
        stats.delta_performance_securities,
    )
    assert [amount.value_normalized / rate for amount in actual] == list(expected)
    assert (
        stats.delta_performance_currencies
        == record_keeper.get_currency("CZK").zero_amount
    )


@pytest.mark.parametrize(
    "names",
    [names for n in range(1, 5) for names in combinations(ACCOUNTS, n)],
    ids="+".join,
)
def test_cash_flow_explains_change_of_balance(names: tuple[str, ...]) -> None:
    """Start balance, flows and gains add up to the end balance, and the gains are
    assigned to securities or currencies, also if prices and rates change."""

    rk = _create_record_keeper("EUR")
    _add_cash(rk, _day(2), 800)
    rk.add_cash_transfer("", _day(3), "Bank", "Savings", 200, 200)
    _add_trade(rk, 4, SecurityTransactionType.BUY, 30, 10)
    rk.add_security_transfer("", _day(5), "Fund", 10, "Broker", "Broker 2")
    _set_rate_and_price(rk, date(2024, 1, 20), 26, 12)

    stats = _calculate(rk, names)

    base = rk.get_currency("CZK")
    _, accounts = _select(rk, names)
    start, end = (
        sum((a.get_balance(base, day) for a in accounts), start=base.zero_amount)
        for day in (START - timedelta(days=1), END)
    )
    flows = stats.inflows.balance - stats.outflows.balance
    gains = stats.delta_performance_securities + stats.delta_performance_currencies
    assert start + flows + gains == end

    # held on January 20, when 1 EUR became 26 CZK and the price 12 EUR
    shares = {"Broker": 20, "Broker 2": 10}
    cash = {"Bank": 1000 + 800 - 200 - 300, "Savings": 500 + 200}
    securities_gain = sum(shares.get(name, 0) for name in names) * (12 * 26 - 10 * 25)
    currencies_gain = sum(cash.get(name, 0) for name in names)
    assert stats.delta_performance_securities.value_normalized == securities_gain
    assert stats.delta_performance_currencies.value_normalized == currencies_gain


def test_transactions_after_end_date_are_skipped() -> None:
    """Without a date filter the reports end today, but there can be transactions
    in the future."""

    rk = _create_record_keeper("CZK")
    _add_cash(rk, _day(2), 800)
    _add_cash(rk, _day(5, month=2), -300)
    base = rk.get_currency("CZK")

    stats = calculate_cash_flow(rk.transactions, rk.accounts, base, None, END)
    assert stats.incomes.balance.value_normalized == 800
    assert stats.expenses.balance == base.zero_amount
    assert stats.delta_performance == base.zero_amount

    periodic = calculate_periodic_cash_flow(
        rk.transactions, rk.accounts, base, PeriodType.MONTH, None, END
    )
    assert [stats.period for stats in periodic] == ["Jan 2024", "Average", "Total"]
    assert periodic[0].incomes.balance.value_normalized == 800
    assert periodic[0].expenses.balance == base.zero_amount


@pytest.mark.parametrize("period_type", PeriodType)
def test_only_transactions_after_end_date(period_type: PeriodType) -> None:
    """The reports are empty if all transactions are in the future."""

    rk = _create_record_keeper("CZK")
    _add_cash(rk, _day(5, month=2), 800)
    base = rk.get_currency("CZK")

    stats = calculate_cash_flow(rk.transactions, rk.accounts, base, None, END)
    assert stats.incomes.balance == base.zero_amount
    assert stats.delta_total == base.zero_amount

    periodic = calculate_periodic_cash_flow(
        rk.transactions, rk.accounts, base, period_type, None, END
    )
    assert len(periodic) == 3
    assert periodic[-1].delta_total == base.zero_amount


def test_transactions_before_start_date_are_refused() -> None:
    """They cannot be displayed in any period."""

    rk = _create_record_keeper("CZK")
    _add_cash(rk, _day(2), 800)

    with pytest.raises(ValueError, match="Unexpected Transaction date"):
        calculate_cash_flow(
            rk.transactions, rk.accounts, rk.get_currency("CZK"), date(2024, 1, 3), END
        )


def test_calculate_periodic_cash_flow() -> None:
    """Months without an income do not lower the average savings rate."""

    rk = _create_record_keeper("CZK")
    for account in rk.cash_accounts:
        rk.edit_cash_account(account.path, account.path, 0, "")
    _add_cash(rk, _day(2), 800)
    _add_cash(rk, _day(3), -400)
    _add_cash(rk, _day(3, month=2), -100)
    _add_cash(rk, _day(3, month=3), 1000)

    periodic = calculate_periodic_cash_flow(
        rk.transactions,
        rk.accounts,
        rk.get_currency("CZK"),
        PeriodType.MONTH,
        START,
        date(2024, 3, 31),
    )

    assert [stats.period for stats in periodic] == [
        "Jan 2024",
        "Feb 2024",
        "Mar 2024",
        "Average",
        "Total",
    ]
    january, february, march, average, total = periodic
    assert january.savings_rate == Decimal("0.5")
    assert february.savings_rate.is_nan()
    assert march.savings_rate == 1
    assert average.savings_rate == Decimal("0.75")
    assert average.incomes.balance.value_normalized == 600
    assert total.incomes.balance.value_normalized == 1800
    assert total.expenses.balance.value_normalized == 500
    assert total.savings_rate.is_nan()


def test_average_savings_rate_without_income() -> None:
    """The average is unknown if no period has a savings rate."""

    rk = _create_record_keeper("CZK")
    _add_cash(rk, _day(2), -100)
    _add_cash(rk, _day(3, year=2025), -100)

    periodic = calculate_periodic_cash_flow(
        rk.transactions,
        rk.accounts,
        rk.get_currency("CZK"),
        PeriodType.YEAR,
        None,
        None,
    )

    assert [stats.period for stats in periodic[:-2]] == ["2024", "2025"]
    assert periodic[-2].savings_rate.is_nan()
