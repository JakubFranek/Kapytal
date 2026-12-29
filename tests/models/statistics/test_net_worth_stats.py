from datetime import datetime, timedelta
from decimal import Decimal

import pytest
from src.models.model_objects.cash_objects import CashAccount
from src.models.model_objects.currency_objects import (
    CashAmount,
    ConversionFactorNotFoundError,
    Currency,
    ExchangeRate,
)
from src.models.model_objects.security_objects import (
    Security,
    SecurityAccount,
    SecurityTransaction,
    SecurityTransactionType,
)
from src.models.statistics.net_worth_stats import (
    AssetStats,
    AssetType,
    calculate_asset_stats,
    calculate_net_worth_over_time,
)
from src.models.user_settings import user_settings

NOW = datetime.now(user_settings.settings.time_zone)
TODAY = NOW.date()


def _currencies() -> tuple[Currency, Currency]:
    """Returns CZK and EUR, 1 EUR = 25 CZK."""

    czk = Currency("CZK", 2)
    eur = Currency("EUR", 2)
    ExchangeRate(eur, czk).set_rate(TODAY - timedelta(days=10), Decimal(25))
    return czk, eur


def _trade(
    security: Security,
    shares: int,
    security_account: SecurityAccount,
    cash_account: CashAccount,
    type_: SecurityTransactionType = SecurityTransactionType.BUY,
) -> None:
    SecurityTransaction(
        "",
        NOW - timedelta(days=5 if type_ == SecurityTransactionType.BUY else 4),
        type_,
        security,
        shares,
        CashAmount(1, security.currency),
        security_account,
        cash_account,
    )


def _to_dict(stats: AssetStats) -> dict[str, tuple]:
    """Returns {path: (base amount, native amount)} of an item and its children."""

    native = stats.amount_native
    result = {
        stats.path: (
            stats.amount_base.value_normalized,
            None if native is None else native.value_normalized,
        )
    }
    for child in stats.children:
        assert child.parent is stats
        result |= _to_dict(child)
    return result


def test_calculate_asset_stats() -> None:
    """Assets are grouped by currency, and by security type and security."""

    czk, eur = _currencies()
    wallet = CashAccount("Wallet", czk, CashAmount(1000, czk))
    bank = CashAccount("Bank", eur, CashAmount(100, eur))
    empty = CashAccount("Empty", eur, CashAmount(0, eur))
    fund = Security("World", "WRLD", "ETF", eur, 0)
    fund.set_price(TODAY, CashAmount(2, eur))
    share = Security("Local", "", "Stock", czk, 0)
    share.set_price(TODAY, CashAmount(30, czk))
    broker_1 = SecurityAccount("Broker 1")
    broker_2 = SecurityAccount("Broker 2")
    _trade(fund, 10, broker_1, bank)
    _trade(fund, 20, broker_2, bank)
    _trade(share, 5, broker_1, wallet)

    currencies, securities = calculate_asset_stats(
        [wallet, bank, empty, broker_1, broker_2], czk
    )

    assert currencies.asset_type == AssetType.CURRENCY
    assert _to_dict(currencies) == {
        "Currencies": (995 + 70 * 25, None),
        "Currencies/CZK": (995, None),
        "Currencies/CZK/Wallet": (995, None),
        "Currencies/EUR": (70 * 25, 70),
        "Currencies/EUR/Bank": (70 * 25, 70),
    }
    assert securities.asset_type == AssetType.SECURITY
    assert _to_dict(securities) == {
        "Securities": (60 * 25 + 150, None),
        "Securities/ETF": (60 * 25, None),
        "Securities/ETF/World": (60 * 25, 60),
        "Securities/ETF/World/Broker 1": (20 * 25, 20),
        "Securities/ETF/World/Broker 2": (40 * 25, 40),
        "Securities/Stock": (150, None),
        "Securities/Stock/Local": (150, None),
        "Securities/Stock/Local/Broker 1": (150, None),
    }
    short_names = {
        security.name: security.short_name
        for type_ in securities.children
        for security in type_.children
    }
    assert short_names == {"World": "WRLD", "Local": None}


@pytest.mark.parametrize("name", ["Bitcoin", "EUR", "Securities", "Currencies"])
@pytest.mark.parametrize("type_", ["Bitcoin", "EUR", "Securities", "Currencies"])
def test_calculate_asset_stats_same_names(name: str, type_: str) -> None:
    """Securities, types and currencies of the same name are not mixed up."""

    czk, eur = _currencies()
    bank = CashAccount("Bank", eur, CashAmount(100, eur))
    security = Security(name, "", type_, eur, 0)
    security.set_price(TODAY, CashAmount(2, eur))
    broker = SecurityAccount("Broker")
    _trade(security, 10, broker, bank)

    currencies, securities = calculate_asset_stats([bank, broker], czk)

    assert _to_dict(currencies) == {
        "Currencies": (90 * 25, None),
        "Currencies/EUR": (90 * 25, 90),
        "Currencies/EUR/Bank": (90 * 25, 90),
    }
    assert _to_dict(securities) == {
        "Securities": (20 * 25, None),
        f"Securities/{type_}": (20 * 25, None),
        f"Securities/{type_}/{name}": (20 * 25, 20),
        f"Securities/{type_}/{name}/Broker": (20 * 25, 20),
    }


def test_calculate_asset_stats_sold_security() -> None:
    """Sold securities are left out, so they need neither a price nor a rate."""

    czk, eur = _currencies()
    usd = Currency("USD", 2)
    bank = CashAccount("Bank", usd, CashAmount(0, usd))
    security = Security("Sold", "", "Stock", usd, 0)
    broker = SecurityAccount("Broker")
    _trade(security, 10, broker, bank)
    with pytest.raises(ConversionFactorNotFoundError):
        calculate_asset_stats([broker], czk)

    _trade(security, 10, broker, bank, SecurityTransactionType.SELL)

    _, securities = calculate_asset_stats([broker], czk)
    assert _to_dict(securities) == {"Securities": (0, None)}
    assert broker.get_balance(eur) == eur.zero_amount


def test_calculate_net_worth_over_time() -> None:
    """Days without a change are left out, except for the last one."""

    czk, eur = _currencies()
    bank = CashAccount("Bank", eur, CashAmount(100, eur))
    security = Security("World", "", "ETF", eur, 0)
    for days, price in ((5, 1), (2, 3)):
        security.set_price(TODAY - timedelta(days=days), CashAmount(price, eur))
    broker = SecurityAccount("Broker")
    _trade(security, 10, broker, bank)

    net_worth = calculate_net_worth_over_time(
        [bank, broker], czk, TODAY - timedelta(days=5), TODAY
    )

    assert net_worth == (
        (TODAY - timedelta(days=5), CashAmount(100 * 25, czk)),
        (TODAY - timedelta(days=2), CashAmount(120 * 25, czk)),
        (TODAY, CashAmount(120 * 25, czk)),
    )
