import math
from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Decimal
from itertools import permutations
from types import NoneType
from typing import Any
from uuid import UUID

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st
from src.models.base_classes.account import UnrelatedAccountError
from src.models.model_objects.cash_objects import CashAccount
from src.models.model_objects.currency_objects import CashAmount, Currency, ExchangeRate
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
from tests.models.test_assets.composites import (
    account_groups,
    cash_accounts,
    currencies,
    everything_except,
    names,
    securities,
    security_accounts,
    security_transactions,
    security_transfers,
    valid_decimals,
)
lazy from src.models.model_objects.account_group import AccountGroup


@given(name=names(), parent=st.none() | account_groups())
def test_creation(name: str, parent: AccountGroup | None) -> None:
    security_account = SecurityAccount(name, parent)
    expected_path = parent.path + "/" + name if parent is not None else name
    assert security_account.name == name
    assert security_account.parent == parent
    assert security_account.securities == {}
    assert security_account.related_securities == set()
    assert security_account.currency is None
    assert security_account.transactions == ()
    assert security_account.__repr__() == f"SecurityAccount({expected_path})"


@given(
    security_account=security_accounts(),
    transaction=everything_except(SecurityRelatedTransaction),
)
def test_validate_transaction_invalid_type(
    security_account: SecurityAccount, transaction: Any
) -> None:
    with pytest.raises(
        TypeError,
        match=r"Parameter 'transaction' must be a SecurityRelatedTransaction.",
    ):
        security_account._validate_transaction(transaction)


@given(
    security_account=security_accounts(),
    transaction=security_transactions() | security_transfers(),
)
def test_validate_transaction_unrelated(
    security_account: SecurityAccount, transaction: SecurityRelatedTransaction
) -> None:
    assume(not transaction.is_account_related(security_account))
    with pytest.raises(UnrelatedAccountError):
        security_account._validate_transaction(transaction)


@given(
    security_account=security_accounts(),
    security=securities(),
    type_=everything_except(SharesType),
)
def test_get_shares_invalid_type(
    security_account: SecurityAccount, security: Security, type_: Any
) -> None:
    with pytest.raises(TypeError):
        security_account.get_shares(security, type_)


@given(
    currency_a=currencies(),
    currency_b=currencies(),
    price_a=valid_decimals(min_value=0, max_value=1e6),
    price_b=valid_decimals(min_value=0, max_value=1e6),
    shares_a=st.integers(min_value=1, max_value=1e6),
    shares_b=st.integers(min_value=1, max_value=1e6),
    exchange_rate=valid_decimals(min_value=Decimal("0.01"), max_value=1e6, decimals=2),
)
def test_get_balance(
    currency_a: Currency,
    currency_b: Currency,
    price_a: Decimal,
    price_b: Decimal,
    shares_a: int,
    shares_b: int,
    exchange_rate: Decimal,
) -> None:
    assume(currency_a != currency_b)
    price_a = round(price_a, 4)
    price_b = round(price_b, 4)
    datetime_ = datetime.now(user_settings.settings.time_zone)
    date_ = datetime_.date()
    exchange_rate_obj = ExchangeRate(currency_a, currency_b)
    exchange_rate_obj.set_rate(date_, exchange_rate)
    account = SecurityAccount("Test")
    security_a = Security("A", "A", "ETF", currency_a, 1)
    security_b = Security("B", "B", "ETF", currency_b, 1)
    security_a.set_price(date_, CashAmount(price_a, currency_a))
    security_b.set_price(date_, CashAmount(price_b, currency_b))
    d = defaultdict(lambda: Decimal(0))
    d[security_a] += shares_a
    d[security_b] += shares_b
    account._securities_history = [(datetime_, d)]
    account._update_balances()
    balance_a = account.get_balance(currency_a)
    balance_b = account.get_balance(currency_b)
    expected_a = shares_a * security_a.price + shares_b * security_b.price.convert(
        currency_a
    )
    expected_b = (
        shares_a * security_a.price.convert(currency_b) + shares_b * security_b.price
    )
    assert math.isclose(
        balance_a.value_normalized, expected_a.value_normalized, rel_tol=1e-12
    )
    assert math.isclose(
        balance_b.value_normalized, expected_b.value_normalized, rel_tol=1e-12
    )


@given(currency=currencies(), data=st.data())
def test_get_balance_with_date(
    currency: Currency,
    data: st.DataObject,
) -> None:
    security = Security("NAME", "SYMB", "TYPE", currency, 1)

    account: SecurityAccount = data.draw(security_accounts())
    cash_account: CashAccount = data.draw(cash_accounts(currency=currency))
    t1: SecurityTransaction = data.draw(
        security_transactions(
            security_account=account, cash_account=cash_account, security=security
        )
    )
    t2: SecurityTransaction = data.draw(
        security_transactions(
            security_account=account, cash_account=cash_account, security=security
        )
    )
    t3: SecurityTransaction = data.draw(
        security_transactions(
            security_account=account, cash_account=cash_account, security=security
        )
    )

    t1._datetime = datetime.now(user_settings.settings.time_zone) - timedelta(days=5)
    t2._datetime = datetime.now(user_settings.settings.time_zone) - timedelta(days=3)
    t3._datetime = datetime.now(user_settings.settings.time_zone)
    t1._chronological_key = None
    t2._chronological_key = None
    t3._chronological_key = None
    transactions = [t1, t2, t3]
    security.set_price(t1.date_ - timedelta(days=10), CashAmount(1, currency))
    account.update()
    transaction_sum_3 = sum(
        (
            (t.security.price * t.get_shares(account)).convert(currency)
            for t in transactions
        ),
        start=currency.zero_amount,
    )
    transaction_sum_2 = sum(
        (
            (t.security.price * t.get_shares(account)).convert(currency)
            for t in transactions[:-1]
        ),
        start=currency.zero_amount,
    )
    transaction_sum_1 = sum(
        (
            (t.security.price * t.get_shares(account)).convert(currency)
            for t in transactions[:-2]
        ),
        start=currency.zero_amount,
    )

    latest_balance = account.get_balance(currency)
    balance_3 = account.get_balance(currency, t3.date_)
    balance_2 = account.get_balance(currency, t2.date_)
    balance_1 = account.get_balance(currency, t1.date_)
    balance_0 = account.get_balance(currency, t1.date_ - timedelta(days=10))
    balance_1x = account.get_balance(currency, t1.date_ + timedelta(days=1))

    assert latest_balance == transaction_sum_3
    assert balance_3 == latest_balance
    assert balance_2 == transaction_sum_2
    assert balance_1 == transaction_sum_1
    assert balance_0 == currency.zero_amount
    assert balance_1x == transaction_sum_1

    assert account.currency == currency
    assert account.related_securities == {security}


@given(
    currency=currencies(),
    price_a=valid_decimals(min_value=0, max_value=1e6),
    price_b=valid_decimals(min_value=0, max_value=1e6),
    shares_a=st.integers(min_value=1, max_value=1e6),
    shares_b=st.integers(min_value=1, max_value=1e6),
)
def test_get_balance_same_currency_securities(
    currency: Currency,
    price_a: Decimal,
    price_b: Decimal,
    shares_a: int,
    shares_b: int,
) -> None:
    datetime_ = datetime.now(user_settings.settings.time_zone)
    date_ = datetime_.date()
    account = SecurityAccount("Test")
    security_a = Security("A", "A", "ETF", currency, 1)
    security_b = Security("B", "B", "ETF", currency, 1)
    security_a.set_price(date_, CashAmount(price_a, currency))
    security_b.set_price(date_, CashAmount(price_b, currency))
    d = defaultdict(lambda: Decimal(0))
    d[security_a] += shares_a
    d[security_b] += shares_b
    account._securities_history = [(datetime_, d)]
    account._update_balances()
    balance_a = account.get_balance(currency)
    balance_b = account.get_balance(currency)
    expected_a = shares_a * security_a.price + shares_b * security_b.price.convert(
        currency
    )
    expected_b = (
        shares_a * security_a.price.convert(currency) + shares_b * security_b.price
    )
    assert round(balance_a.value_normalized, 10) == round(
        expected_a.value_normalized, 10
    )
    assert round(balance_b.value_normalized, 10) == round(
        expected_b.value_normalized, 10
    )


def test_get_average_price_with_transfers() -> None:
    account = SecurityAccount("Test")
    account_2 = SecurityAccount("Original Buyer")
    usd = Currency("USD", 2)
    cash_account = CashAccount("Test", usd, CashAmount(0, usd))
    security = Security("Alphabet", "ABC", "Stock", usd, 1)

    SecurityTransaction(
        "test",
        datetime.now(user_settings.settings.time_zone) - timedelta(days=4),
        SecurityTransactionType.BUY,
        security,
        5,
        CashAmount(5, usd),
        account_2,
        cash_account,
    )
    SecurityTransaction(
        "test",
        datetime.now(user_settings.settings.time_zone) - timedelta(days=3),
        SecurityTransactionType.BUY,
        security,
        5,
        CashAmount(3, usd),
        account_2,
        cash_account,
    )
    SecurityTransfer(
        "transfer",
        datetime.now(user_settings.settings.time_zone) - timedelta(days=2),
        security,
        5,
        account_2,
        account,
    )
    SecurityTransaction(
        "test",
        datetime.now(user_settings.settings.time_zone) - timedelta(days=1),
        SecurityTransactionType.BUY,
        security,
        5,
        CashAmount(6, usd),
        account,
        cash_account,
    )

    avg_price = account.get_average_amount_per_share(security)
    assert avg_price == CashAmount(5, usd)


@given(security=everything_except(Security))
def test_get_average_price_invalid_type(security: Any) -> None:
    account = SecurityAccount("Test")
    with pytest.raises(TypeError, match=r"Parameter 'security' must be a Security."):
        account.get_average_amount_per_share(security)


@given(security=securities())
def test_get_average_price_invalid_security(security: Security) -> None:
    account = SecurityAccount("Test")
    with pytest.raises(ValueError, match=r"is not related to this SecurityAccount."):
        account.get_average_amount_per_share(security)


def test_get_average_price_specific_date() -> None:
    account = SecurityAccount("Test")
    account_2 = SecurityAccount("Original Buyer")
    usd = Currency("USD", 2)
    cash_account = CashAccount("Test", usd, CashAmount(0, usd))
    security = Security("Alphabet", "ABC", "Stock", usd, 1)
    security_dummy = Security("Dummy", "DUMMY", "Stock", usd, 1)
    today = datetime.now(user_settings.settings.time_zone)

    SecurityTransaction(
        "test",
        today - timedelta(days=5),
        SecurityTransactionType.BUY,
        security,
        5,
        CashAmount(5, usd),
        account_2,
        cash_account,
    )
    SecurityTransaction(
        "test",
        today - timedelta(days=4),
        SecurityTransactionType.BUY,
        security,
        5,
        CashAmount(3, usd),
        account_2,
        cash_account,
    )
    SecurityTransfer(
        "transfer",
        today - timedelta(days=3),
        security_dummy,
        5,
        account_2,
        account,
    )
    SecurityTransfer(
        "transfer",
        today - timedelta(days=3),
        security,
        5,
        account_2,
        account,
    )
    SecurityTransaction(
        "test",
        today - timedelta(days=2),
        SecurityTransactionType.BUY,
        security,
        5,
        CashAmount(6, usd),
        account,
        cash_account,
    )
    SecurityTransaction(
        "test",
        today - timedelta(days=1),
        SecurityTransactionType.BUY,
        security_dummy,
        5,
        CashAmount(6, usd),
        account,
        cash_account,
    )
    SecurityTransaction(
        "test",
        today,
        SecurityTransactionType.BUY,
        security,
        5,
        CashAmount(6, usd),
        account,
        cash_account,
    )

    avg_price = account.get_average_amount_per_share(
        security, today - timedelta(days=2)
    )
    assert avg_price == CashAmount(5, usd)


@given(date_=everything_except((datetime, NoneType)))
def test_get_average_price_invalid_datetime_type(date_: Any) -> None:
    account = SecurityAccount("Test")
    usd = Currency("USD", 2)
    security = Security("Alphabet", "ABC", "Stock", usd, 1)

    with pytest.raises(TypeError, match=r"datetime or None"):
        account.get_average_amount_per_share(security, date_)


def test_get_average_price_invalid_date_value() -> None:
    account = SecurityAccount("Test")
    usd = Currency("USD", 2)
    security = Security("Alphabet", "ABC", "Stock", usd, 1)
    today = datetime.now(user_settings.settings.time_zone)

    with pytest.raises(ValueError, match=r"not in this SecurityAccount"):
        account.get_average_amount_per_share(security, today - timedelta(days=7))


@given(currency=everything_except((Currency, NoneType)))
def test_get_average_price_invalid_currency_type(currency: Any) -> None:
    account = SecurityAccount("Test")
    usd = Currency("USD", 2)
    security = Security("Alphabet", "ABC", "Stock", usd, 1)
    datetime_ = datetime.now(user_settings.settings.time_zone)

    with pytest.raises(TypeError, match=r"Currency or None"):
        account.get_average_amount_per_share(security, datetime_, currency)


def test_get_average_price_invalid_currency() -> None:
    usd = Currency("USD", 2)
    eur = Currency("EUR", 2)

    account = SecurityAccount("Test")
    cash_account = CashAccount("Test", usd, usd.zero_amount)

    security = Security("Alphabet", "ABC", "Stock", usd, 1)
    datetime_ = datetime.now(user_settings.settings.time_zone)

    SecurityTransaction(
        "buy",
        datetime_,
        SecurityTransactionType.BUY,
        security,
        5,
        CashAmount(5, usd),
        account,
        cash_account,
    )

    avg_amount = account.get_average_amount_per_share(security, datetime_, eur)
    assert avg_amount.is_nan()


def test_get_shares_for_datetime() -> None:
    account = SecurityAccount("Test")
    account_2 = SecurityAccount("Original Buyer")
    usd = Currency("USD", 2)
    cash_account = CashAccount("Test", usd, CashAmount(0, usd))
    security = Security("Alphabet", "ABC", "Stock", usd, 1)
    security_dummy = Security("Dummy", "DUMMY", "Stock", usd, 1)
    security_unrelated = Security("Unrelated", "UNREL", "Stock", usd, 1)
    today = datetime.now(user_settings.settings.time_zone)

    SecurityTransaction(
        "test",
        today - timedelta(days=5),
        SecurityTransactionType.BUY,
        security,
        5,
        CashAmount(5, usd),
        account_2,
        cash_account,
    )
    SecurityTransaction(
        "test",
        today - timedelta(days=4),
        SecurityTransactionType.BUY,
        security,
        5,
        CashAmount(3, usd),
        account_2,
        cash_account,
    )
    SecurityTransfer(
        "transfer",
        today - timedelta(days=3),
        security_dummy,
        5,
        account_2,
        account,
    )
    SecurityTransfer(
        "transfer",
        today - timedelta(days=3),
        security,
        5,
        account_2,
        account,
    )
    SecurityTransaction(
        "test",
        today - timedelta(days=2),
        SecurityTransactionType.BUY,
        security,
        5,
        CashAmount(6, usd),
        account,
        cash_account,
    )
    SecurityTransaction(
        "test",
        today - timedelta(days=1),
        SecurityTransactionType.BUY,
        security_dummy,
        5,
        CashAmount(6, usd),
        account,
        cash_account,
    )
    SecurityTransaction(
        "test",
        today,
        SecurityTransactionType.BUY,
        security,
        5,
        CashAmount(6, usd),
        account,
        cash_account,
    )

    shares_latest = account.get_shares_for_datetime(security)
    assert shares_latest == 15

    shares_today = account.get_shares_for_datetime(security, today)
    shares_today_2 = account_2.get_shares_for_datetime(security, today)
    assert shares_today == 15
    assert shares_today_2 == 5

    shares_2d_ago = account.get_shares_for_datetime(security, today - timedelta(days=2))
    shares_2d_ago_2 = account_2.get_shares_for_datetime(
        security, today - timedelta(days=2)
    )
    assert shares_2d_ago == 10
    assert shares_2d_ago_2 == 5

    with pytest.raises(ValueError, match=r"not found in this SecurityAccount"):
        account.get_shares_for_datetime(security_unrelated, today)

    with pytest.raises(ValueError, match=r"not found in this SecurityAccount"):
        account.get_shares_for_datetime(security_unrelated, None)

    with pytest.raises(ValueError, match=r"Datetime not found"):
        account.get_shares_for_datetime(security, today - timedelta(days=10))


@pytest.mark.parametrize("type_", ["sold", "dividend"])
def test_get_balance_no_shares_and_no_price(type_: str) -> None:
    """A security without a price does not matter if the account has no shares."""

    now = datetime.now(user_settings.settings.time_zone)
    currency = Currency("CZK", 2)
    parent = AccountGroup("Group")
    account = SecurityAccount("Broker", parent)
    cash_account = CashAccount("Bank", currency, currency.zero_amount)
    security = Security("Unpriced", "", "Stock", currency, 0)
    types = (
        (SecurityTransactionType.BUY, SecurityTransactionType.SELL)
        if type_ == "sold"
        else (SecurityTransactionType.DIVIDEND,)
    )
    for transaction_type in types:
        SecurityTransaction(
            "",
            now,
            transaction_type,
            security,
            1,
            CashAmount(1, currency),
            account,
            cash_account,
        )

    assert account.securities == {security: 0}
    assert account.get_balance(currency) == currency.zero_amount
    assert account.get_balance(currency, now.date()) == currency.zero_amount
    assert parent.get_balance(currency) == currency.zero_amount


def _create_accounts_with_shares() -> tuple[
    Security, SecurityAccount, SecurityAccount, SecurityAccount
]:
    """The first account buys 10 shares for 5 USD, the second one 10 for 10 USD."""

    usd = Currency("USD", 2)
    cash_account = CashAccount("Bank", usd, usd.zero_amount)
    security = Security("Alphabet", "ABC", "Stock", usd, 1)
    account_1, account_2, account_3 = (SecurityAccount(name) for name in "123")
    for account, price in ((account_1, 5), (account_2, 10)):
        SecurityTransaction(
            "",
            datetime(2024, 1, 1, tzinfo=user_settings.settings.time_zone),
            SecurityTransactionType.BUY,
            security,
            10,
            CashAmount(price, usd),
            account,
            cash_account,
        )
    return security, account_1, account_2, account_3


# the order of transactions with the same time depends on their random UUIDs
@pytest.mark.parametrize("uuids", permutations((UUID(int=1), UUID(int=2))))
@pytest.mark.parametrize("day", [1, 2])
def test_get_average_price_opposite_transfers(
    uuids: tuple[UUID, UUID], day: int
) -> None:
    """Transfers in both directions can have the same time."""

    security, account_1, account_2, _ = _create_accounts_with_shares()
    time = datetime(2024, 1, day, tzinfo=user_settings.settings.time_zone)
    SecurityTransfer("", time, security, 10, account_1, account_2, uuids[0])
    SecurityTransfer("", time, security, 10, account_2, account_1, uuids[1])

    averages = [
        account.get_average_amount_per_share(security).value_normalized
        for account in (account_1, account_2)
    ]

    # the result depends on which of the transfers is taken as the first one
    assert averages in ([Decimal("6.25"), Decimal("7.5")], [Decimal("7.5"), 8.75])


@pytest.mark.parametrize("uuids", permutations((UUID(int=1), UUID(int=2))))
def test_get_average_price_there_and_back(uuids: tuple[UUID, UUID]) -> None:
    """The shares must be received first if they are returned at the same time."""

    security, account_1, _, account_3 = _create_accounts_with_shares()
    time = datetime(2024, 1, 2, tzinfo=user_settings.settings.time_zone)
    SecurityTransfer("", time, security, 10, account_1, account_3, uuids[0])
    SecurityTransfer("", time, security, 10, account_3, account_1, uuids[1])

    for account in (account_1, account_3):
        assert account.get_average_amount_per_share(security).value_normalized == 5


@pytest.mark.parametrize("uuids", permutations(UUID(int=i) for i in range(1, 4)))
def test_get_average_price_chained_transfers(uuids: tuple[UUID, ...]) -> None:
    """Shares can be passed on by several transfers with the same time."""

    security, account_1, _, account_3 = _create_accounts_with_shares()
    account_4, account_5 = SecurityAccount("4"), SecurityAccount("5")
    time = datetime(2024, 1, 1, tzinfo=user_settings.settings.time_zone)
    SecurityTransfer("", time, security, 10, account_1, account_3, uuids[0])
    SecurityTransfer("", time, security, 10, account_3, account_4, uuids[1])
    SecurityTransfer("", time, security, 10, account_4, account_5, uuids[2])

    assert account_5.get_average_amount_per_share(security).value_normalized == 5


def test_get_average_price_many_transfers(monkeypatch: pytest.MonkeyPatch) -> None:
    """The number of steps does not grow exponentially with the transfers."""

    security, account_1, _, account_3 = _create_accounts_with_shares()
    n_transfers = 24
    accounts = (account_1, account_3)
    for i in range(n_transfers):
        SecurityTransfer(
            "",
            datetime(2024, 1, 2 + i, tzinfo=user_settings.settings.time_zone),
            security,
            10,
            accounts[i % 2],
            accounts[(i + 1) % 2],
        )
    n_multiplications = 0
    original = CashAmount.__mul__

    def multiply(self: CashAmount, other: object) -> CashAmount:
        nonlocal n_multiplications
        n_multiplications += 1
        return original(self, other)

    monkeypatch.setattr(CashAmount, "__mul__", multiply)

    average = account_1.get_average_amount_per_share(security)

    assert average.value_normalized == 5
    assert n_multiplications <= n_transfers + 1
