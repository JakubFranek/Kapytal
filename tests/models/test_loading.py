"""Tests for loading of data saved by older versions, or edited by hand."""

import json
import time
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo
lazy from collections.abc import Iterator

import pytest
from src.models.json.custom_json_decoder import CustomJSONDecoder
from src.models.json.custom_json_encoder import CustomJSONEncoder
from src.models.model_objects.cash_objects import CashTransactionType
from src.models.model_objects.security_objects import SecurityTransactionType
from src.models.record_keeper import RecordKeeper
from src.models.user_settings import user_settings
from src.models.user_settings.user_settings_class import UserSettings
from src.views.constants import TransactionTableColumn


@pytest.fixture
def _different_time_zones(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """The system is in New York, but the user selected Tokyo in Settings."""

    settings = UserSettings()
    settings.time_zone = ZoneInfo("Asia/Tokyo")
    monkeypatch.setattr(user_settings, "settings", settings)
    monkeypatch.setenv("TZ", "America/New_York")
    time.tzset()
    yield
    monkeypatch.undo()
    time.tzset()


def _to_dict(record_keeper: RecordKeeper) -> dict[str, Any]:
    serialized = record_keeper.serialize(lambda _: None)
    return json.loads(json.dumps(serialized, cls=CustomJSONEncoder))


def _load(data: dict[str, Any]) -> RecordKeeper:
    decoded = json.loads(json.dumps(data), cls=CustomJSONDecoder)
    if isinstance(decoded, RecordKeeper):
        return decoded
    return RecordKeeper.deserialize(decoded, lambda _: None)


def _get_record_keeper() -> RecordKeeper:
    """Has one Transaction of each type."""

    record_keeper = RecordKeeper()
    record_keeper.add_currency("CZK", 2)
    record_keeper.add_security("ACME", "", "Stock", "CZK", 0)
    for name in ("Cash A", "Cash B"):
        record_keeper.add_cash_account(name, "CZK", 0, "")
    for name in ("Security A", "Security B"):
        record_keeper.add_security_account(name)
    datetime_ = datetime(2024, 1, 1, 12, tzinfo=user_settings.settings.time_zone)
    record_keeper.add_cash_transaction(
        "expense",
        datetime_,
        CashTransactionType.EXPENSE,
        "Cash A",
        "Payee",
        [("Food", Decimal(10))],
        [("Tag", Decimal(10))],
    )
    expense = record_keeper.cash_transactions[0]
    record_keeper.add_refund(
        "refund",
        datetime_,
        expense.uuid,
        "Cash A",
        "Payee",
        [("Food", Decimal(1))],
        [("Tag", Decimal(1))],
    )
    record_keeper.add_cash_transfer(
        "transfer", datetime_, "Cash A", "Cash B", Decimal(1), Decimal(1)
    )
    record_keeper.add_security_transaction(
        "buy",
        datetime_,
        SecurityTransactionType.BUY,
        "ACME",
        Decimal(1),
        Decimal(1),
        "Security A",
        "Cash A",
    )
    record_keeper.add_security_transfer(
        "security transfer", datetime_, "ACME", Decimal(1), "Security A", "Security B"
    )
    return record_keeper


@pytest.mark.usefixtures("_different_time_zones")
def test_time_without_zone() -> None:
    """Old versions saved the time as entered, in the time zone from Settings."""

    data = _to_dict(_get_record_keeper())
    for transaction in data["transactions"]:
        transaction["datetime"] = "2024-01-01T12:00:00"

    record_keeper = _load(data)

    assert len(record_keeper.transactions) == 5
    expected = datetime(2024, 1, 1, 12, tzinfo=ZoneInfo("Asia/Tokyo"))
    for transaction in record_keeper.transactions:
        assert transaction.datetime_ == expected


def test_reserved_names() -> None:
    """Older versions allowed the name "Total". Such a file can still be opened, and
    everything can be renamed."""

    data = _to_dict(_get_record_keeper())
    text = json.dumps(data)
    for name in ("Food", "Tag", "Payee"):
        text = text.replace(f'"{name}"', '"Total"').replace(f'"{name}:', '"Total:')
    text = text.replace('"Food ', '"Total ').replace('"Tag ', '"Total ')

    record_keeper = _load(json.loads(text))

    assert [category.path for category in record_keeper.categories] == ["Total"]
    assert [tag.name for tag in record_keeper.tags] == ["Total"]
    assert [payee.name for payee in record_keeper.payees] == ["Total"]
    assert _to_dict(_load(_to_dict(record_keeper))) == _to_dict(record_keeper)
    category = record_keeper.categories[0]
    category.name = "Food"
    with pytest.raises(ValueError, match="reserved"):
        category.name = "Total"


def test_initial_balance_is_saved_exactly() -> None:
    """The initial balance is not rounded to the decimals of the Currency."""

    record_keeper = RecordKeeper()
    record_keeper.add_currency("CZK", 2)
    record_keeper.add_cash_account("Cash", "CZK", "1.23456", "")

    loaded = _load(_to_dict(record_keeper))

    balance = loaded.cash_accounts[0].initial_balance
    assert balance.value_normalized == Decimal("1.23456")


def test_prices_which_are_not_numbers_are_skipped() -> None:
    """A file with such prices can be opened, because they contain no information."""

    record_keeper = _get_record_keeper()
    security = record_keeper.securities[0]
    data = _to_dict(record_keeper)
    data["securities"][0]["date_price_pairs"] = [
        ["2024-01-01", "1"],
        ["2024-01-02", "NaN"],
        ["2024-01-03", "Infinity"],
    ]

    security = _load(data).securities[0]

    assert list(security.price_history) == [date(2024, 1, 1)]


@pytest.mark.parametrize("load", [False, True])
def test_order_of_accounts(*, load: bool) -> None:
    """Accounts are sorted by their path regardless of upper and lower case, also
    after a group is renamed and after a file is loaded."""

    record_keeper = RecordKeeper()
    record_keeper.add_currency("CZK", 2)
    record_keeper.add_account_group("a")
    for path in ("a/account", "B account"):
        record_keeper.add_cash_account(path, "CZK", 0, "")
    for path in ("a/security account", "B security account"):
        record_keeper.add_security_account(path)

    if load:
        position = 1
        record_keeper = _load(_to_dict(record_keeper))
    else:
        position = 0
        record_keeper.edit_account_group("a", "c")

    cash_paths = [account.path for account in record_keeper.cash_accounts]
    security_paths = [account.path for account in record_keeper.security_accounts]
    assert cash_paths.index("B account") == position
    assert security_paths.index("B security account") == position


def test_settings_with_different_columns() -> None:
    """If the columns of the table changed since the settings were saved, the saved
    order of the others is kept."""

    order = tuple(reversed(TransactionTableColumn))
    settings = UserSettings()
    settings.transaction_table_column_order = order
    data = settings.serialize()
    names = data["transaction_table_column_order"]
    names[1] = "REMOVED_COLUMN"

    loaded = UserSettings.deserialize(data)

    new_order = loaded.transaction_table_column_order
    assert new_order == (order[0], *order[2:], order[1])


def test_settings_without_decimals() -> None:
    """Missing settings have the same values as new settings."""

    data = UserSettings().serialize()
    del data["exchange_rate_decimals"]
    del data["amount_per_share_decimals"]

    loaded = UserSettings.deserialize(data)

    default = UserSettings()
    assert loaded.exchange_rate_decimals == default.exchange_rate_decimals
    assert loaded.amount_per_share_decimals == default.amount_per_share_decimals
