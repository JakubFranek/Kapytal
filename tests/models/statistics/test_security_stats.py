import math
import sys
from datetime import datetime, timedelta
from decimal import Decimal
from itertools import permutations
from typing import Any
from unittest.mock import Mock

import pytest
from hypothesis import given
from hypothesis import strategies as st
from src.models.model_objects.cash_objects import CashAccount
from src.models.model_objects.currency_objects import CashAmount, Currency, ExchangeRate
from src.models.model_objects.security_objects import (
    CostBasis,
    Security,
    SecurityAccount,
    SecurityTransaction,
    SecurityTransactionType,
    SecurityTransfer,
)
from src.models.statistics import security_stats
from src.models.statistics.security_stats import (
    SecurityAccountStats,
    SecurityStats,
    SecurityStatsData,
    _calculate_return_percentage,
    _safe_convert,
    calculate_irr,
    calculate_total_irr,
)
from src.models.user_settings import user_settings

NO_PARENT: Any = None  # not needed for the values of one account


@pytest.fixture(autouse=True)
def _fixed_today(monkeypatch: pytest.MonkeyPatch) -> None:
    """The tests and the tested code both read the current date, so a run across
    midnight would fail. Returns per year also depend on leap years."""

    now = datetime(2025, 6, 15, 12, tzinfo=user_settings.settings.time_zone)
    fixed_datetime = Mock(wraps=datetime, now=Mock(return_value=now))
    for module in (sys.modules[__name__], security_stats):
        monkeypatch.setattr(module, "datetime", fixed_datetime)


def test_calculate_irr_empty() -> None:
    account = SecurityAccount("Test 1")
    usd = Currency("USD", 2)
    security = Security("Alphabet", "ABC", "Stock", usd, 1)

    irr = calculate_irr(security, [account])
    assert irr.is_nan()


def test_calculate_irr_zero() -> None:
    account = SecurityAccount("Test 1")
    usd = Currency("USD", 2)
    cash_account = CashAccount("Test Cash", usd, CashAmount(0, usd))
    security = Security("Alphabet", "ABC", "Stock", usd, 1)
    today = datetime.now(user_settings.settings.time_zone)

    security.set_price(today.date() - timedelta(days=365), CashAmount(1, usd))

    SecurityTransaction(
        "test",
        today - timedelta(days=365),
        SecurityTransactionType.BUY,
        security,
        1,
        CashAmount(1, usd),
        account,
        cash_account,
    )

    irr = calculate_irr(security, [account])
    assert not irr.is_nan()
    assert abs(irr) < Decimal("1e-12")


def test_calculate_irr_positive() -> None:
    account = SecurityAccount("Test 1")
    usd = Currency("USD", 2)
    cash_account = CashAccount("Test Cash", usd, CashAmount(0, usd))
    security = Security("Alphabet", "ABC", "Stock", usd, 1)
    today = datetime.now(user_settings.settings.time_zone)

    security.set_price(today.date() - timedelta(days=365), CashAmount(1, usd))
    security.set_price(today.date(), CashAmount("1.1", usd))

    SecurityTransaction(
        "test",
        today - timedelta(days=365),
        SecurityTransactionType.BUY,
        security,
        1,
        CashAmount(1, usd),
        account,
        cash_account,
    )

    irr = calculate_irr(security, [account])
    assert not irr.is_nan()
    assert math.isclose(irr, 0.1)


def test_calculate_irr_no_shares() -> None:
    account = SecurityAccount("Test 1")
    usd = Currency("USD", 2)
    cash_account = CashAccount("Test Cash", usd, CashAmount(0, usd))
    security = Security("Alphabet", "ABC", "Stock", usd, 1)
    today = datetime.now(user_settings.settings.time_zone)

    SecurityTransaction(
        "test",
        today - timedelta(days=365),
        SecurityTransactionType.BUY,
        security,
        1,
        CashAmount(1, usd),
        account,
        cash_account,
    )
    SecurityTransaction(
        "test",
        today - timedelta(days=365),
        SecurityTransactionType.SELL,
        security,
        1,
        CashAmount(1, usd),
        account,
        cash_account,
    )

    irr = calculate_irr(security, [account])
    assert irr.is_nan()


def test_calculate_irr_with_full_sell() -> None:
    account = SecurityAccount("Test 1")
    usd = Currency("USD", 2)
    cash_account = CashAccount("Test Cash", usd, CashAmount(0, usd))
    security = Security("Alphabet", "ABC", "Stock", usd, 1)
    today = datetime.now(user_settings.settings.time_zone)

    security.set_price(today.date() - timedelta(days=365), CashAmount(1, usd))

    SecurityTransaction(
        "test",
        today - timedelta(days=365),
        SecurityTransactionType.BUY,
        security,
        1,
        CashAmount(1, usd),
        account,
        cash_account,
    )
    SecurityTransaction(
        "test",
        today,
        SecurityTransactionType.SELL,
        security,
        1,
        CashAmount(1, usd),
        account,
        cash_account,
    )

    irr = calculate_irr(security, [account])
    assert not irr.is_nan()
    assert math.isclose(irr, 0, abs_tol=1e-12)


def test_calculate_irr_with_partial_sell() -> None:
    account = SecurityAccount("Test 1")
    usd = Currency("USD", 2)
    cash_account = CashAccount("Test Cash", usd, CashAmount(0, usd))
    security = Security("Alphabet", "ABC", "Stock", usd, 1)
    today = datetime.now(user_settings.settings.time_zone)

    security.set_price(today.date() - timedelta(days=365), CashAmount(1, usd))
    security.set_price(today.date(), CashAmount(2, usd))

    SecurityTransaction(
        "test",
        today - timedelta(days=365),
        SecurityTransactionType.BUY,
        security,
        2,
        CashAmount(1, usd),
        account,
        cash_account,
    )
    SecurityTransaction(
        "test",
        today,
        SecurityTransactionType.SELL,
        security,
        1,
        CashAmount(2, usd),
        account,
        cash_account,
    )

    irr = calculate_irr(security, [account])
    assert not irr.is_nan()
    assert math.isclose(irr, 1)


def test_calculate_irr_future_dates() -> None:
    """IRR is unknown if there are future transactions."""

    account = SecurityAccount("Test 1")
    usd = Currency("USD", 2)
    cash_account = CashAccount("Test Cash", usd, CashAmount(0, usd))
    security = Security("Alphabet", "ABC", "Stock", usd, 1)
    today = datetime.now(user_settings.settings.time_zone)

    security.set_price(today.date(), CashAmount(1, usd))

    SecurityTransaction(
        "test",
        today + timedelta(days=1),
        SecurityTransactionType.BUY,
        security,
        1,
        CashAmount(1, usd),
        account,
        cash_account,
    )

    assert calculate_irr(security, [account]).is_nan()
    assert calculate_total_irr([account], usd).is_nan()
    SecurityStatsData([security], [account], usd)


def test_calculate_total_irr_sold_security_without_price() -> None:
    """A security that was sold does not need a price."""

    usd = Currency("USD", 2)
    account = SecurityAccount("Test 1")
    cash_account = CashAccount("Test Cash", usd, CashAmount(0, usd))
    security = Security("Alphabet", "ABC", "Stock", usd, 1)
    now = datetime.now(user_settings.settings.time_zone)
    for days, type_, price in (
        (730, SecurityTransactionType.BUY, 1),
        (365, SecurityTransactionType.SELL, 2),
    ):
        SecurityTransaction(
            "",
            now - timedelta(days=days),
            type_,
            security,
            1,
            CashAmount(price, usd),
            account,
            cash_account,
        )

    irr = calculate_total_irr([account], usd)
    assert math.isclose(irr, 1)


def test_security_stats_data_shares_only_transferred() -> None:
    """Gain per share is zero in an account that has not bought any shares."""

    usd = Currency("USD", 2)
    sender = SecurityAccount("Sender")
    recipient = SecurityAccount("Recipient")
    cash_account = CashAccount("Test Cash", usd, CashAmount(0, usd))
    security = Security("Alphabet", "ABC", "Stock", usd, 1)
    now = datetime.now(user_settings.settings.time_zone)
    security.set_price(now.date(), CashAmount(3, usd))
    SecurityTransaction(
        "",
        now - timedelta(days=2),
        SecurityTransactionType.BUY,
        security,
        10,
        CashAmount(1, usd),
        sender,
        cash_account,
    )
    SecurityTransfer("", now - timedelta(days=1), security, 4, sender, recipient)

    account_stats = SecurityStats(security, [sender, recipient], usd).account_stats

    stats = {item.name: item for item in account_stats}["Recipient"]
    assert stats.gain_total_native == CashAmount(8, usd)
    assert stats.gain_per_share_total_native == usd.zero_amount
    assert stats.gain_per_share_total_base == usd.zero_amount


def test_calculate_irr_positive_same_date() -> None:
    account = SecurityAccount("Test 1")
    currency = Currency("USD", 2)
    cash_account = CashAccount("Test Cash", currency, CashAmount(0, currency))
    security = Security("Alphabet", "ABC", "Stock", currency, 1)
    today = datetime.now(user_settings.settings.time_zone)

    security.set_price(today.date() - timedelta(days=365), CashAmount(1, currency))
    security.set_price(today.date(), CashAmount("1.1", currency))

    SecurityTransaction(
        "test",
        today - timedelta(days=365),
        SecurityTransactionType.BUY,
        security,
        1,
        CashAmount(1, currency),
        account,
        cash_account,
    )

    SecurityTransaction(
        "test",
        today,
        SecurityTransactionType.BUY,
        security,
        1,
        CashAmount(1, currency),
        account,
        cash_account,
    )

    irr = calculate_irr(security, [account])
    assert not irr.is_nan()
    assert math.isclose(irr, 0.2)  # -1 a year ago, 2 * 1.1 - 1 today


def test_calculate_total_irr_positive() -> None:
    account = SecurityAccount("Test 1")
    currency = Currency("USD", 2)
    cash_account = CashAccount("Test Cash", currency, CashAmount(0, currency))
    security = Security("Alphabet", "ABC", "Stock", currency, 1)
    today = datetime.now(user_settings.settings.time_zone)

    security.set_price(today.date() - timedelta(days=365), CashAmount(1, currency))
    security.set_price(today.date(), CashAmount("1.1", currency))

    SecurityTransaction(
        "test",
        today - timedelta(days=365),
        SecurityTransactionType.BUY,
        security,
        1,
        CashAmount(1, currency),
        account,
        cash_account,
    )

    irr = calculate_total_irr([account], currency)
    assert not irr.is_nan()
    assert math.isclose(irr, 0.1)


def test_calculate_total_irr_positive_same_date() -> None:
    account = SecurityAccount("Test 1")
    currency = Currency("USD", 2)
    cash_account = CashAccount("Test Cash", currency, CashAmount(0, currency))
    security = Security("Alphabet", "ABC", "Stock", currency, 1)
    today = datetime.now(user_settings.settings.time_zone)

    security.set_price(today.date() - timedelta(days=365), CashAmount(1, currency))
    security.set_price(today.date(), CashAmount("1.1", currency))

    SecurityTransaction(
        "test",
        today - timedelta(days=365),
        SecurityTransactionType.BUY,
        security,
        1,
        CashAmount(1, currency),
        account,
        cash_account,
    )

    SecurityTransaction(
        "test",
        today,
        SecurityTransactionType.BUY,
        security,
        1,
        CashAmount(1, currency),
        account,
        cash_account,
    )

    irr = calculate_total_irr([account], currency)
    assert not irr.is_nan()
    assert math.isclose(irr, 0.2)  # -1 a year ago, 2 * 1.1 - 1 today


def test_calculate_total_irr_no_shares() -> None:
    account = SecurityAccount("Test 1")
    currency = Currency("USD", 2)
    cash_account = CashAccount("Test Cash", currency, CashAmount(0, currency))
    security = Security("Alphabet", "ABC", "Stock", currency, 1)
    today = datetime.now(user_settings.settings.time_zone)

    SecurityTransaction(
        "test",
        today - timedelta(days=365),
        SecurityTransactionType.BUY,
        security,
        1,
        CashAmount(1, currency),
        account,
        cash_account,
    )
    SecurityTransaction(
        "test",
        today - timedelta(days=365),
        SecurityTransactionType.SELL,
        security,
        1,
        CashAmount(1, currency),
        account,
        cash_account,
    )

    irr = calculate_total_irr([account], currency)
    assert irr.is_nan()


def test_calculate_total_irr_empty() -> None:
    account = SecurityAccount("Test 1")
    currency = Currency("USD", 2)

    irr = calculate_total_irr([account], currency)
    assert irr.is_nan()


def test_calculate_total_irr_no_currency() -> None:
    account = SecurityAccount("Test 1")

    irr = calculate_total_irr([account], None)
    assert irr.is_nan()


def test_calculate_total_irr_only_transfers() -> None:
    account_1 = SecurityAccount("Test 1")
    account_2 = SecurityAccount("Test 2")
    currency = Currency("USD", 2)
    security = Security("Alphabet", "ABC", "Stock", currency, 1)
    today = datetime.now(user_settings.settings.time_zone)

    SecurityTransfer(
        "test",
        today - timedelta(days=365),
        security,
        1,
        account_1,
        account_2,
    )

    irr = calculate_total_irr([account_1, account_2], currency)
    assert irr.is_nan()


def test_security_account_stats() -> None:
    account = SecurityAccount("Test 1")
    usd = Currency("USD", 2)
    eur = Currency("EUR", 2)

    cash_account = CashAccount("Test Cash", usd, CashAmount(0, usd))
    security = Security("Alphabet", "ABC", "Stock", usd, 1)
    today = datetime.now(user_settings.settings.time_zone)

    security.set_price(today.date() - timedelta(days=365), CashAmount(1, usd))
    security.set_price(today.date(), CashAmount(4, usd))

    exchange_rate = ExchangeRate(usd, eur)
    old_rate = Decimal(1)
    exchange_rate.set_rate(today.date() - timedelta(days=365), old_rate)
    rate = Decimal("0.9")
    exchange_rate.set_rate(today.date(), rate)

    SecurityTransaction(
        "buy",
        today - timedelta(days=365),
        SecurityTransactionType.BUY,
        security,
        2,
        CashAmount(1, usd),
        account,
        cash_account,
    )
    SecurityTransaction(
        "dividend",
        today,
        SecurityTransactionType.DIVIDEND,
        security,
        2,
        CashAmount("0.1", usd),
        account,
        cash_account,
    )
    SecurityTransaction(
        "sell",
        today,
        SecurityTransactionType.SELL,
        security,
        1,
        CashAmount(2, usd),
        account,
        cash_account,
    )

    stats = SecurityAccountStats(security, account, eur, NO_PARENT)

    assert stats.name == account.path
    assert (
        stats.__repr__() == f"SecurityAccountStats('{security.name}', '{account.path}')"
    )
    assert stats.is_base == (eur == security.currency)

    assert stats.shares_owned == Decimal(1)
    assert stats.shares_sold == Decimal(1)
    assert stats.shares_bought == Decimal(2)
    assert stats.shares_transferred == Decimal(0)

    assert stats.price_market_native == CashAmount(4, usd)
    assert stats.price_market_base == CashAmount(4 * rate, eur)
    assert stats.price_avg_buy_native == CashAmount(1, usd)
    assert stats.price_avg_sell_native == CashAmount(2, usd)
    assert stats.price_avg_buy_base == CashAmount(1 * old_rate, eur)
    assert stats.price_avg_sell_base == CashAmount(2 * rate, eur)
    assert stats.amount_avg_dividend_native == CashAmount("0.1", usd)
    assert stats.amount_avg_dividend_base == CashAmount("0.09", eur)

    assert stats.value_current_native == CashAmount(4, usd)
    assert stats.value_current_base == CashAmount(4 * rate, eur)

    assert stats.value_sold_native == CashAmount(2, usd)
    assert stats.value_sold_base == CashAmount(2 * rate, eur)

    assert stats.value_bought_native == CashAmount(2, usd)
    assert stats.value_bought_base == CashAmount(2 * old_rate, eur)

    assert stats.gain_unrealized_native == CashAmount(3, usd)
    assert stats.gain_unrealized_base == CashAmount(4 * rate - 1, eur)
    assert stats.return_pct_unrealized_native == Decimal(300)
    assert stats.return_pct_unrealized_base == Decimal(260)

    assert stats.gain_realized_native == CashAmount("1.2", usd)  # +0.2 for dividend
    assert stats.gain_realized_base == CashAmount("0.98", eur)
    assert stats.value_dividend_native == CashAmount("0.2", usd)
    assert stats.value_dividend_base == CashAmount("0.18", eur)
    assert stats.return_pct_realized_native == Decimal(110)
    assert stats.return_pct_realized_base == Decimal(89)

    assert stats.gain_total_native == CashAmount("4.2", usd)
    assert stats.gain_total_base == CashAmount("3.58", eur)
    assert stats.gain_total_currency == CashAmount(Decimal("-0.2"), eur)
    assert stats.return_pct_total_native == Decimal(210)
    assert stats.return_pct_total_base == Decimal(179)

    assert math.isclose(stats.irr_pct_total_native, 210)
    assert math.isclose(stats.irr_pct_total_base, 179)


def test_security_stats() -> None:
    account_1 = SecurityAccount("Test 1")
    account_2 = SecurityAccount("Test 2")
    usd = Currency("USD", 2)
    eur = Currency("EUR", 2)

    cash_account = CashAccount("Test Cash", usd, CashAmount(0, usd))
    security = Security("Alphabet", "ABC", "Stock", usd, 1)
    today = datetime.now(user_settings.settings.time_zone)

    security.set_price(today.date() - timedelta(days=365), CashAmount(1, usd))
    security.set_price(today.date(), CashAmount(4, usd))

    exchange_rate = ExchangeRate(usd, eur)
    old_rate = Decimal(1)
    exchange_rate.set_rate(today.date() - timedelta(days=365), old_rate)
    rate = Decimal("0.9")
    exchange_rate.set_rate(today.date(), rate)

    SecurityTransaction(
        "test",
        today - timedelta(days=365),
        SecurityTransactionType.BUY,
        security,
        2,
        CashAmount(1, usd),
        account_1,
        cash_account,
    )
    SecurityTransaction(
        "test",
        today,
        SecurityTransactionType.SELL,
        security,
        1,
        CashAmount(2, usd),
        account_1,
        cash_account,
    )

    SecurityTransaction(
        "test",
        today - timedelta(days=365),
        SecurityTransactionType.BUY,
        security,
        1,
        CashAmount(1, usd),
        account_2,
        cash_account,
    )
    SecurityTransaction(
        "test",
        today,
        SecurityTransactionType.DIVIDEND,
        security,
        1,
        CashAmount("0.1", usd),
        account_2,
        cash_account,
    )
    SecurityTransaction(
        "test",
        today,
        SecurityTransactionType.SELL,
        security,
        1,
        CashAmount(2, usd),
        account_2,
        cash_account,
    )

    stats = SecurityStats(security, [account_1, account_2], eur)

    assert stats.name == security.name
    assert stats.__repr__() == "SecurityStats('Alphabet')"
    assert stats.is_base == (eur == security.currency)

    assert stats.shares_owned == Decimal(1)
    assert stats.shares_sold == Decimal(2)
    assert stats.shares_bought == Decimal(3)
    assert stats.shares_transferred == Decimal(0)

    assert stats.price_market_native == CashAmount(4, usd)
    assert stats.price_avg_buy_native == CashAmount(1, usd)
    assert stats.price_avg_sell_native == CashAmount(2, usd)
    assert stats.price_avg_buy_base == CashAmount(1 * old_rate, eur)
    assert stats.price_avg_sell_base == CashAmount(2 * rate, eur)

    assert stats.value_current_native == CashAmount(4, usd)
    assert stats.value_current_base == CashAmount(4 * rate, eur)

    assert stats.value_sold_native == CashAmount(4, usd)
    assert stats.value_sold_base == CashAmount(4 * rate, eur)

    assert stats.value_bought_native == CashAmount(3, usd)
    assert stats.value_bought_base == CashAmount(3 * old_rate, eur)

    assert stats.gain_unrealized_native == CashAmount(3, usd)
    assert stats.gain_unrealized_base == CashAmount(4 * rate - 1, eur)
    assert stats.return_pct_unrealized_native == Decimal(300)
    assert stats.return_pct_unrealized_base == Decimal(260)

    assert stats.gain_realized_native == CashAmount("2.1", usd)
    assert stats.gain_realized_base == CashAmount(
        4 * rate - 2 + rate * Decimal("0.1"), eur
    )
    assert math.isclose(stats.return_pct_realized_native, 103.33333333333)
    assert stats.return_pct_realized_base == Decimal(83)

    assert stats.gain_total_native == CashAmount("5.1", usd)
    assert stats.gain_total_base == CashAmount(
        4 * rate - 1 + 4 * rate - 2 + rate * Decimal("0.1"), eur
    )
    assert stats.gain_total_currency == CashAmount(Decimal("-0.3"), eur)
    assert stats.return_pct_total_native == Decimal(170)
    assert stats.return_pct_total_base == Decimal(143)

    assert math.isclose(stats.irr_pct_total_native, 170)
    assert math.isclose(stats.irr_pct_total_base, 143)


def test_security_stats_data() -> None:
    account_1 = SecurityAccount("Test 1")
    account_2 = SecurityAccount("Test 2")
    usd = Currency("USD", 2)
    eur = Currency("EUR", 2)

    cash_account = CashAccount("Test Cash", usd, CashAmount(0, usd))
    security_1 = Security("Alphabet", "ABC", "Stock", usd, 1)
    security_2 = Security("Wowazon", "WAZ", "Stock", usd, 1)
    today = datetime.now(user_settings.settings.time_zone)

    security_1.set_price(today.date() - timedelta(days=365), CashAmount(1, usd))
    security_1.set_price(today.date(), CashAmount(4, usd))

    security_2.set_price(today.date() - timedelta(days=365), CashAmount(2, usd))
    security_2.set_price(today.date(), CashAmount(4, usd))

    exchange_rate = ExchangeRate(usd, eur)
    old_rate = Decimal(1)
    exchange_rate.set_rate(today.date() - timedelta(days=365), old_rate)
    rate = Decimal("0.9")
    exchange_rate.set_rate(today.date(), rate)

    SecurityTransaction(
        "test",
        today - timedelta(days=365),
        SecurityTransactionType.BUY,
        security_1,
        2,
        CashAmount(1, usd),
        account_1,
        cash_account,
    )
    SecurityTransaction(
        "test",
        today,
        SecurityTransactionType.SELL,
        security_1,
        1,
        CashAmount(2, usd),
        account_1,
        cash_account,
    )

    SecurityTransaction(
        "test",
        today - timedelta(days=365),
        SecurityTransactionType.BUY,
        security_2,
        2,
        CashAmount(1, usd),
        account_2,
        cash_account,
    )
    SecurityTransaction(
        "test",
        today,
        SecurityTransactionType.DIVIDEND,
        security_2,
        1,
        CashAmount("0.1", usd),
        account_2,
        cash_account,
    )
    SecurityTransaction(
        "test",
        today,
        SecurityTransactionType.SELL,
        security_2,
        1,
        CashAmount(2, usd),
        account_2,
        cash_account,
    )

    stats = SecurityStatsData([security_1, security_2], [account_1, account_2], eur)

    total_stats = stats.total_stats

    assert stats.__repr__() == "SecurityStatsData(len=1)"
    assert total_stats.__repr__() == "TotalSecurityStats(name=Total)"
    assert total_stats.name == "Total"
    assert total_stats.is_base is False

    assert total_stats.value_current_base == CashAmount((4 + 4) * rate, eur)
    assert total_stats.value_current_native == CashAmount(8, usd)

    assert total_stats.cost_basis_realized_base == CashAmount(4 * old_rate - 2, eur)
    assert total_stats.cost_basis_realized_native == CashAmount(2, usd)

    assert total_stats.cost_basis_unrealized_base == CashAmount(4 * old_rate - 2, eur)
    assert total_stats.cost_basis_unrealized_native == CashAmount(2, usd)

    assert total_stats.gain_unrealized_base == CashAmount(8 * rate - 2, eur)
    assert total_stats.gain_unrealized_native == CashAmount(6, usd)

    assert total_stats.gain_realized_base == CashAmount(
        4 * rate - 2 + rate * Decimal("0.1"), eur
    )
    assert total_stats.gain_realized_native == CashAmount("2.1", usd)

    assert total_stats.gain_total_base == CashAmount(
        12 * rate - 4 + rate * Decimal("0.1"), eur
    )
    assert total_stats.gain_total_native == CashAmount("8.1", usd)

    assert total_stats.gain_total_currency == CashAmount("-0.4", eur)

    assert total_stats.return_pct_unrealized_base == Decimal(260)
    assert total_stats.return_pct_unrealized_native == Decimal(300)

    # 80% of the sold shares, and dividends of 0.09 EUR from shares bought for 4 EUR
    assert total_stats.return_pct_realized_base == Decimal("82.25")
    assert total_stats.return_pct_realized_native == Decimal("102.5")

    assert total_stats.return_pct_total_base == Decimal("172.25")
    assert total_stats.return_pct_total_native == Decimal("202.5")

    assert math.isclose(total_stats.irr_pct_total_base, 172.25)
    assert math.isclose(total_stats.irr_pct_total_native, 202.5)


def test_security_stats_data_no_transactions() -> None:
    account_1 = SecurityAccount("Test 1")
    account_2 = SecurityAccount("Test 2")
    usd = Currency("USD", 2)
    eur = Currency("EUR", 2)

    security_1 = Security("Alphabet", "ABC", "Stock", usd, 1)
    security_2 = Security("Wowazon", "WAZ", "Stock", usd, 1)
    today = datetime.now(user_settings.settings.time_zone)

    security_1.set_price(today.date() - timedelta(days=365), CashAmount(1, usd))
    security_1.set_price(today.date(), CashAmount(4, usd))

    security_2.set_price(today.date() - timedelta(days=365), CashAmount(2, usd))
    security_2.set_price(today.date(), CashAmount(4, usd))

    exchange_rate = ExchangeRate(usd, eur)
    old_rate = Decimal(1)
    exchange_rate.set_rate(today.date() - timedelta(days=365), old_rate)
    rate = Decimal("0.9")
    exchange_rate.set_rate(today.date(), rate)

    stats = SecurityStatsData([security_1, security_2], [account_1, account_2], eur)

    total_stats = stats.total_stats

    assert stats.__repr__() == "SecurityStatsData(len=1)"
    assert total_stats.__repr__() == "TotalSecurityStats(name=Total)"
    assert total_stats.is_base is False


def test_calculate_return_percentage_empty_tuple_denom() -> None:
    result = _calculate_return_percentage(
        nom=CashAmount(1, Currency("USD", 2)), denom=()
    )
    assert result == Decimal(0)


def test_calculate_return_percentage_tuple_of_none_denom() -> None:
    result = _calculate_return_percentage(
        nom=CashAmount(1, Currency("USD", 2)), denom=(None,)
    )
    assert result == Decimal(0)


def test_calculate_return_percentage_none_denom() -> None:
    result = _calculate_return_percentage(
        nom=CashAmount(1, Currency("USD", 2)), denom=None
    )
    assert result == Decimal(0)


def test_calculate_return_percentage_tuple_of_zero_denom() -> None:
    currency = Currency("USD", 2)
    result = _calculate_return_percentage(
        nom=CashAmount(1, currency),
        denom=(CashAmount(0, currency), CashAmount(0, currency)),
    )
    assert result == Decimal(0)


def test_safe_convert_no_conversion_found() -> None:
    result = _safe_convert(CashAmount(1, Currency("EUR", 2)), Currency("USD", 2))
    assert result.is_nan()


def test_security_account_stats_simple() -> None:
    account = SecurityAccount("Test 1")
    usd = Currency("USD", 2)

    cash_account = CashAccount("Test Cash", usd, CashAmount(0, usd))
    security = Security("Alphabet", "ABC", "Stock", usd, 1)
    today = datetime.now(user_settings.settings.time_zone)

    security.set_price(today.date() - timedelta(days=365), CashAmount(1, usd))
    security.set_price(today.date(), CashAmount(3, usd))

    SecurityTransaction(
        "buy",
        today - timedelta(days=365),
        SecurityTransactionType.BUY,
        security,
        10,
        CashAmount(1, usd),
        account,
        cash_account,
    )
    SecurityTransaction(
        "sell",
        today,
        SecurityTransactionType.SELL,
        security,
        10,
        CashAmount(2, usd),
        account,
        cash_account,
    )

    stats = SecurityAccountStats(security, account, usd, NO_PARENT)

    assert stats.name == account.path
    assert (
        stats.__repr__() == f"SecurityAccountStats('{security.name}', '{account.path}')"
    )
    assert stats.is_base is True

    assert stats.shares_owned == Decimal(0)
    assert stats.shares_sold == Decimal(10)
    assert stats.shares_bought == Decimal(10)
    assert stats.shares_transferred == Decimal(0)

    assert stats.price_market_native == CashAmount(3, usd)
    assert stats.price_avg_buy_native.is_nan()  # no shares are left
    assert stats.price_avg_sell_native == CashAmount(2, usd)
    assert stats.amount_avg_dividend_native == CashAmount(0, usd)

    assert stats.value_current_native == CashAmount(0, usd)

    assert stats.value_sold_native == CashAmount(20, usd)

    assert stats.value_bought_native == CashAmount(10, usd)

    assert stats.gain_unrealized_native == CashAmount(0, usd)
    assert stats.return_pct_unrealized_native == Decimal(0)

    assert stats.gain_realized_native == CashAmount(10, usd)
    assert stats.value_dividend_native == CashAmount(0, usd)
    assert stats.return_pct_realized_native == Decimal(100)

    assert stats.gain_total_native == CashAmount(10, usd)
    assert stats.return_pct_total_native == Decimal(100)

    assert math.isclose(stats.irr_pct_total_native, 100)


def test_security_account_stats_simple_dividend() -> None:
    account = SecurityAccount("Test 1")
    usd = Currency("USD", 2)

    cash_account = CashAccount("Test Cash", usd, CashAmount(0, usd))
    security = Security("Alphabet", "ABC", "Stock", usd, 1)
    today = datetime.now(user_settings.settings.time_zone)

    security.set_price(today.date() - timedelta(days=365), CashAmount(1, usd))
    security.set_price(today.date(), CashAmount(3, usd))

    SecurityTransaction(
        "buy",
        today - timedelta(days=365),
        SecurityTransactionType.BUY,
        security,
        10,
        CashAmount(1, usd),
        account,
        cash_account,
    )
    SecurityTransaction(
        "dividend",
        today,
        SecurityTransactionType.DIVIDEND,
        security,
        10,
        CashAmount("0.1", usd),
        account,
        cash_account,
    )

    stats = SecurityAccountStats(security, account, usd, NO_PARENT)

    assert stats.name == account.path
    assert (
        stats.__repr__() == f"SecurityAccountStats('{security.name}', '{account.path}')"
    )
    assert stats.is_base is True

    assert stats.shares_owned == Decimal(10)
    assert stats.shares_sold == Decimal(0)
    assert stats.shares_bought == Decimal(10)
    assert stats.shares_transferred == Decimal(0)
    assert stats.shares_paid_dividend == Decimal(10)

    assert stats.price_market_native == CashAmount(3, usd)
    assert stats.price_avg_buy_native == CashAmount(1, usd)
    assert stats.price_avg_sell_native == CashAmount(0, usd)
    assert stats.amount_avg_dividend_native == CashAmount("0.1", usd)

    assert stats.value_current_native == CashAmount(30, usd)

    assert stats.value_sold_native == CashAmount(0, usd)

    assert stats.value_bought_native == CashAmount(10, usd)

    assert stats.gain_unrealized_native == CashAmount(20, usd)
    assert stats.return_pct_unrealized_native == Decimal(200)

    assert stats.gain_realized_native == CashAmount(1, usd)
    assert stats.value_dividend_native == CashAmount(1, usd)
    assert stats.return_pct_realized_native == Decimal(10)

    assert stats.gain_total_native == CashAmount(21, usd)
    assert stats.return_pct_total_native == Decimal(210)

    assert math.isclose(stats.irr_pct_total_native, 210)


def test_security_account_stats_simple_dividend_twice() -> None:
    account = SecurityAccount("Test 1")
    usd = Currency("USD", 2)

    cash_account = CashAccount("Test Cash", usd, CashAmount(0, usd))
    security = Security("Alphabet", "ABC", "Stock", usd, 1)
    today = datetime.now(user_settings.settings.time_zone)

    security.set_price(today.date() - timedelta(days=365), CashAmount(1, usd))
    security.set_price(today.date(), CashAmount(3, usd))

    SecurityTransaction(
        "buy",
        today - timedelta(days=365),
        SecurityTransactionType.BUY,
        security,
        10,
        CashAmount(1, usd),
        account,
        cash_account,
    )
    SecurityTransaction(
        "dividend",
        today,
        SecurityTransactionType.DIVIDEND,
        security,
        10,
        CashAmount("0.1", usd),
        account,
        cash_account,
    )
    SecurityTransaction(
        "dividend",
        today,
        SecurityTransactionType.DIVIDEND,
        security,
        10,
        CashAmount("0.1", usd),
        account,
        cash_account,
    )

    stats = SecurityAccountStats(security, account, usd, NO_PARENT)

    assert stats.name == account.path
    assert (
        stats.__repr__() == f"SecurityAccountStats('{security.name}', '{account.path}')"
    )
    assert stats.is_base is True

    assert stats.shares_owned == Decimal(10)
    assert stats.shares_sold == Decimal(0)
    assert stats.shares_bought == Decimal(10)
    assert stats.shares_transferred == Decimal(0)
    assert stats.shares_paid_dividend == Decimal(20)

    assert stats.price_market_native == CashAmount(3, usd)
    assert stats.price_avg_buy_native == CashAmount(1, usd)
    assert stats.price_avg_sell_native == CashAmount(0, usd)
    assert stats.amount_avg_dividend_native == CashAmount("0.1", usd)

    assert stats.value_current_native == CashAmount(30, usd)

    assert stats.value_sold_native == CashAmount(0, usd)

    assert stats.value_bought_native == CashAmount(10, usd)

    assert stats.gain_unrealized_native == CashAmount(20, usd)
    assert stats.return_pct_unrealized_native == Decimal(200)

    assert stats.gain_realized_native == CashAmount(2, usd)
    assert stats.value_dividend_native == CashAmount(2, usd)
    assert stats.return_pct_realized_native == Decimal(20)

    assert stats.gain_total_native == CashAmount(22, usd)
    assert stats.return_pct_total_native == Decimal(220)

    assert math.isclose(stats.irr_pct_total_native, 220)


def test_security_account_stats_simple_dividend_twice_and_sold() -> None:
    account = SecurityAccount("Test 1")
    usd = Currency("USD", 2)

    cash_account = CashAccount("Test Cash", usd, CashAmount(0, usd))
    security = Security("Alphabet", "ABC", "Stock", usd, 1)
    today = datetime.now(user_settings.settings.time_zone)

    security.set_price(today.date() - timedelta(days=365), CashAmount(1, usd))
    security.set_price(today.date(), CashAmount(3, usd))

    SecurityTransaction(
        "buy",
        today - timedelta(days=365),
        SecurityTransactionType.BUY,
        security,
        10,
        CashAmount(1, usd),
        account,
        cash_account,
    )
    SecurityTransaction(
        "dividend",
        today,
        SecurityTransactionType.DIVIDEND,
        security,
        10,
        CashAmount("0.1", usd),
        account,
        cash_account,
    )
    SecurityTransaction(
        "dividend",
        today,
        SecurityTransactionType.DIVIDEND,
        security,
        10,
        CashAmount("0.1", usd),
        account,
        cash_account,
    )
    SecurityTransaction(
        "sell",
        today,
        SecurityTransactionType.SELL,
        security,
        5,
        CashAmount(2, usd),
        account,
        cash_account,
    )

    stats = SecurityAccountStats(security, account, usd, NO_PARENT)

    assert stats.name == account.path
    assert (
        stats.__repr__() == f"SecurityAccountStats('{security.name}', '{account.path}')"
    )
    assert stats.is_base is True

    assert stats.shares_owned == Decimal(5)
    assert stats.shares_sold == Decimal(5)
    assert stats.shares_bought == Decimal(10)
    assert stats.shares_transferred == Decimal(0)
    assert stats.shares_paid_dividend == Decimal(20)

    assert stats.price_market_native == CashAmount(3, usd)
    assert stats.price_avg_buy_native == CashAmount(1, usd)
    assert stats.price_avg_sell_native == CashAmount(2, usd)
    assert stats.amount_avg_dividend_native == CashAmount("0.1", usd)

    assert stats.value_current_native == CashAmount(15, usd)

    assert stats.value_sold_native == CashAmount(10, usd)

    assert stats.value_bought_native == CashAmount(10, usd)

    assert stats.gain_unrealized_native == CashAmount(10, usd)
    assert stats.return_pct_unrealized_native == Decimal(200)

    assert stats.gain_realized_native == CashAmount(2 + 5, usd)
    assert stats.value_dividend_native == CashAmount(2, usd)
    assert stats.return_pct_realized_native == Decimal(120)

    assert stats.gain_total_native == CashAmount(10 + 7, usd)
    assert stats.return_pct_total_native == Decimal(170)

    assert math.isclose(stats.irr_pct_total_native, 170)


def _buy(
    security: Security,
    shares: int,
    price: int,
    account: SecurityAccount,
    days_ago: int = 365,
    type_: SecurityTransactionType = SecurityTransactionType.BUY,
) -> None:
    currency = security.currency
    SecurityTransaction(
        "",
        datetime.now(user_settings.settings.time_zone) - timedelta(days=days_ago),
        type_,
        security,
        shares,
        CashAmount(price, currency),
        account,
        CashAccount("Bank", currency, currency.zero_amount),
    )


def _transfer(
    security: Security,
    shares: int,
    sender: SecurityAccount,
    recipient: SecurityAccount,
    days_ago: int,
) -> None:
    now = datetime.now(user_settings.settings.time_zone)
    time = now - timedelta(days=days_ago)
    SecurityTransfer("", time, security, shares, sender, recipient)


def test_total_irr_of_one_type() -> None:
    """IRR of a type does not include other securities of the same account."""

    usd = Currency("USD", 2)
    account = SecurityAccount("Broker")
    today = datetime.now(user_settings.settings.time_zone).date()
    etf = Security("World", "", "ETF", usd, 0)
    bond = Security("Government", "", "Bond", usd, 0)
    for security, price in ((etf, 200), (bond, 105)):
        _buy(security, 1, 100, account)
        security.set_price(today, CashAmount(price, usd))

    data = SecurityStatsData([etf, bond], [account], usd)

    irr = {stats.name: stats.irr_pct_total_base for stats in data.stats}
    assert irr.keys() == {"ETF", "Bond", "Total"}
    assert math.isclose(irr["ETF"], 100)
    assert math.isclose(irr["Bond"], 5)
    assert math.isclose(irr["Total"], 52.5)


def test_security_stats_average_price_after_transfer() -> None:
    """Transferred shares are not counted twice in the average price."""

    usd = Currency("USD", 2)
    eur = Currency("EUR", 2)
    today = datetime.now(user_settings.settings.time_zone).date()
    rate = ExchangeRate(usd, eur)
    rate.set_rate(today - timedelta(days=365), Decimal(1))
    rate.set_rate(today - timedelta(days=100), Decimal(2))
    account_1, account_2 = SecurityAccount("1"), SecurityAccount("2")
    security = Security("World", "", "ETF", usd, 0)
    security.set_price(today, CashAmount(80, usd))
    _buy(security, 10, 50, account_1, days_ago=365)
    _transfer(security, 10, account_1, account_2, days_ago=200)
    _buy(security, 10, 100, account_2, days_ago=100)

    stats = SecurityStats(security, [account_1, account_2], eur)

    assert stats.price_avg_buy_native == CashAmount(75, usd)
    assert stats.price_avg_buy_base == CashAmount((50 + 2 * 100) / Decimal(2), eur)
    assert stats.value_bought_native == CashAmount(1500, usd)
    assert stats.cost_basis_unrealized_native == CashAmount(1500, usd)
    assert stats.gain_total_native == CashAmount(100, usd)
    assert math.isclose(stats.return_pct_total_native, 100 * 100 / 1500)


def test_security_stats_account_with_dividends_only() -> None:
    """An account without shares does not hide the gain of the other accounts."""

    usd = Currency("USD", 2)
    today = datetime.now(user_settings.settings.time_zone).date()
    account_1, account_2 = SecurityAccount("1"), SecurityAccount("2")
    security = Security("World", "", "ETF", usd, 0)
    security.set_price(today, CashAmount(80, usd))
    _buy(security, 10, 50, account_1)
    _buy(security, 10, 1, account_2, type_=SecurityTransactionType.DIVIDEND)

    stats = SecurityStats(security, [account_1, account_2], usd)

    assert stats.price_avg_buy_native == CashAmount(50, usd)
    assert stats.gain_unrealized_native == CashAmount(300, usd)
    assert stats.gain_total_native == CashAmount(310, usd)


def test_calculate_irr_of_sender() -> None:
    """Shares leave the account at their own average price, so there is no gain."""

    usd = Currency("USD", 2)
    today = datetime.now(user_settings.settings.time_zone).date()
    account_1, account_2 = SecurityAccount("1"), SecurityAccount("2")
    security = Security("World", "", "ETF", usd, 0)
    security.set_price(today, CashAmount(100, usd))
    _buy(security, 10, 100, account_1, days_ago=365)
    _buy(security, 10, 200, account_2, days_ago=365)
    _transfer(security, 5, account_1, account_2, days_ago=100)

    irr = calculate_irr(security, [account_1])
    assert abs(irr) < Decimal("1e-9")


@pytest.fixture
def world() -> Security:
    """A security in EUR, which costs 200 EUR today."""

    security = Security("World", "", "ETF", Currency("EUR", 2), 0)
    today = datetime.now(user_settings.settings.time_zone).date()
    security.set_price(today, CashAmount(200, security.currency))
    return security


SELL = SecurityTransactionType.SELL


def _get_figures(security: Security, *accounts: SecurityAccount) -> dict[str, float]:
    """If there is only one account and no transfer, the figures of the account and of
    the security must be the same."""

    names = ("avg_buy", "bought", "gain_realized", "gain_unrealized", "gain_total")
    names += ("return_realized", "return_unrealized", "return_total")
    stats = SecurityStats(security, accounts, security.currency)

    def get(stats: SecurityStats | SecurityAccountStats) -> dict[str, float]:
        values = (
            stats.price_avg_buy_native.value_normalized,
            stats.value_bought_native.value_normalized,
            stats.gain_realized_native.value_normalized,
            stats.gain_unrealized_native.value_normalized,
            stats.gain_total_native.value_normalized,
            stats.return_pct_realized_native,
            stats.return_pct_unrealized_native,
            stats.return_pct_total_native,
        )
        return dict(zip(names, map(float, values), strict=True))

    figures = get(stats)
    if len(accounts) == 1 and stats.account_stats[0].shares_transferred == 0:
        assert get(stats.account_stats[0]) == pytest.approx(figures, nan_ok=True)
    return figures


def test_average_buy_price_starts_again(world: Security) -> None:
    """Shares which were all sold do not affect the price of shares bought later."""

    account = SecurityAccount("1")
    _buy(world, 1, 100, account, days_ago=30)
    _buy(world, 1, 150, account, days_ago=20, type_=SELL)
    _buy(world, 1, 200, account, days_ago=10)

    assert _get_figures(world, account) == pytest.approx(
        {
            "avg_buy": 200,
            "bought": 300,
            "gain_realized": 50,
            "gain_unrealized": 0,
            "gain_total": 50,
            "return_realized": 50,
            "return_unrealized": 0,
            "return_total": 100 * 50 / 300,
        }
    )


def test_average_buy_price_after_partial_sale(world: Security) -> None:
    """A sale does not change the average, and a later purchase does not change the
    gain of the sale."""

    account = SecurityAccount("1")
    _buy(world, 10, 100, account, days_ago=30)
    _buy(world, 5, 150, account, days_ago=20, type_=SELL)
    assert _get_figures(world, account)["avg_buy"] == 100
    assert _get_figures(world, account)["gain_realized"] == 250

    _buy(world, 10, 200, account, days_ago=10)

    assert _get_figures(world, account) == pytest.approx(
        {
            "avg_buy": (500 + 2000) / 15,
            "bought": 3000,
            "gain_realized": 250,
            "gain_unrealized": 500,
            "gain_total": 750,
            "return_realized": 50,
            "return_unrealized": 20,
            "return_total": 25,
        }
    )


def test_average_buy_price_after_everything_is_sold(world: Security) -> None:
    """There is no average buy price if there are no shares."""

    account = SecurityAccount("1")
    _buy(world, 10, 100, account, days_ago=30)
    _buy(world, 10, 150, account, days_ago=20, type_=SELL)

    figures = _get_figures(world, account)

    assert math.isnan(figures["avg_buy"])
    assert figures["gain_total"] == figures["gain_realized"] == 500
    assert figures["return_total"] == figures["return_realized"] == 50


def test_average_buy_price_after_transfer_of_everything(world: Security) -> None:
    """The cost moves with the shares, so the sender neither gains nor loses."""

    sender, recipient = SecurityAccount("1"), SecurityAccount("2")
    _buy(world, 10, 100, sender, days_ago=30)
    _transfer(world, 10, sender, recipient, days_ago=20)

    assert _get_figures(world, sender)["gain_total"] == 0
    assert abs(calculate_irr(world, [sender])) < Decimal("1e-9")
    assert _get_figures(world, recipient)["avg_buy"] == 100
    assert _get_figures(world, recipient)["gain_unrealized"] == 1000

    _buy(world, 10, 200, sender, days_ago=10)

    assert _get_figures(world, sender)["avg_buy"] == 200
    assert _get_figures(world, recipient)["avg_buy"] == 100
    figures = _get_figures(world, sender, recipient)
    assert figures["avg_buy"] == 150
    assert figures["gain_total"] == figures["gain_unrealized"] == 1000


def test_average_buy_price_if_too_many_shares_are_sold(world: Security) -> None:
    """Until the missing shares are bought back, they are valued at the price for which
    they were sold. The gain of the other shares is not affected."""

    account = SecurityAccount("1")
    _buy(world, 5, 100, account, days_ago=30)
    _buy(world, 8, 150, account, days_ago=20, type_=SELL)
    figures = _get_figures(world, account)
    assert figures["avg_buy"] == 150
    assert figures["gain_realized"] == 5 * (150 - 100)
    assert figures["gain_unrealized"] == -3 * (200 - 150)

    _buy(world, 2, 50, account, days_ago=10)
    figures = _get_figures(world, account)
    assert figures["avg_buy"] == 150
    assert figures["gain_realized"] == 5 * (150 - 100) + 2 * (150 - 50)

    _buy(world, 8, 50, account, days_ago=5)

    assert _get_figures(world, account) == pytest.approx(
        {
            "avg_buy": 50,
            "bought": 1000,
            "gain_realized": 8 * 150 - 5 * 100 - 3 * 50,
            "gain_unrealized": 7 * (200 - 50),
            "gain_total": 8 * 150 + 7 * 200 - 1000,
            "return_realized": 100 * 550 / 650,
            "return_unrealized": 300,
            "return_total": 160,
        }
    )


def test_mortgage(world: Security) -> None:
    """A mortgage is modelled by selling shares first and buying them back later, as in
    the mortgage demo. Neither the loan nor the repayment is a gain."""

    account = SecurityAccount("1")
    _buy(world, 1000, 200, account, days_ago=30, type_=SELL)
    _buy(world, 10, 200, account, days_ago=20)

    figures = _get_figures(world, account)

    assert figures["avg_buy"] == 200
    for name in ("realized", "unrealized", "total"):
        assert figures[f"gain_{name}"] == figures[f"return_{name}"] == 0


@pytest.mark.parametrize("order", list(permutations(range(3))))
def test_average_buy_price_at_the_same_time(
    world: Security, order: tuple[int, ...]
) -> None:
    """Shares are bought first, then transferred and then sold. Transactions with the
    same time are otherwise sorted by their random UUIDs."""

    account, recipient = SecurityAccount("1"), SecurityAccount("2")
    add_transaction = (
        lambda: _buy(world, 10, 200, account, days_ago=20),
        lambda: _transfer(world, 5, account, recipient, days_ago=20),
        lambda: _buy(world, 15, 150, account, days_ago=20, type_=SELL),
    )
    _buy(world, 10, 100, account, days_ago=30)
    for index in order:
        add_transaction[index]()

    assert math.isnan(_get_figures(world, account)["avg_buy"])
    assert _get_figures(world, account)["gain_realized"] == 0
    assert _get_figures(world, recipient)["avg_buy"] == 150


@given(data=st.data())
def test_total_gain_is_exact(data: st.DataObject) -> None:
    """Whatever the order of transactions is, total gain is the current value and all
    income minus all expenses."""

    currency = Currency("EUR", 2)
    security = Security("World", "", "ETF", currency, 0)
    today = datetime.now(user_settings.settings.time_zone).date()
    security.set_price(today, CashAmount(200, currency))
    accounts = [SecurityAccount(name) for name in "123"]
    numbers = st.integers(min_value=1, max_value=20)
    paid = 0
    for days_ago in range(data.draw(numbers), 0, -1):
        type_ = data.draw(st.sampled_from([*SecurityTransactionType, None]))
        shares, price = data.draw(numbers), data.draw(numbers)
        account, other = data.draw(st.permutations(accounts))[:2]
        if type_ is None:
            _transfer(security, shares, account, other, days_ago)
            continue
        _buy(security, shares, price, account, days_ago, type_)
        is_buy = type_ == SecurityTransactionType.BUY
        paid += shares * price * (1 if is_buy else -1)

    stats = SecurityStats(security, accounts, currency)

    gain = stats.shares_owned * 200 - paid
    assert round(stats.gain_total_native, 9) == gain
    for account_stats in stats.account_stats:
        cost = account_stats.cost_basis_unrealized_native.value_normalized
        assert cost * account_stats.shares_owned >= 0


def test_cost_basis_with_unknown_exchange_rate() -> None:
    """An unknown cost affects the average only until the shares are gone."""

    currency = Currency("EUR", 2)
    cost = CostBasis(currency)
    cost.buy(Decimal(1), CashAmount("NaN", currency))
    assert cost.average.is_nan()
    cost.sell(Decimal(1), CashAmount(5, currency))
    cost.buy(Decimal(1), CashAmount(5, currency))

    assert cost.average == CashAmount(5, currency)
    assert cost.realized.is_nan()
