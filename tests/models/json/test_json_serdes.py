import json
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo
lazy from collections.abc import Iterable
lazy from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st
from src.models.custom_exceptions import AlreadyExistsError
from src.models.json.custom_json_decoder import CustomJSONDecoder
from src.models.json.custom_json_encoder import CustomJSONEncoder
from src.models.model_objects.attributes import (
    Attribute,
    AttributeType,
    Category,
    CategoryType,
)
from src.models.model_objects.cash_objects import (
    CashAccount,
    CashTransaction,
    CashTransactionType,
    CashTransfer,
    RefundTransaction,
)
from src.models.model_objects.currency_objects import CashAmount, Currency
from src.models.model_objects.security_objects import (
    SecurityTransaction,
    SecurityTransactionType,
    SecurityTransfer,
)
from src.models.record_keeper import RecordKeeper
from src.models.user_settings import user_settings
from src.models.user_settings.user_settings_class import NumberFormat, UserSettings
from src.views.constants import TransactionTableColumn
from tests.models.test_assets.composites import (
    attributes,
)
from tests.utilities.constants import IBANS_VALID
lazy from src.models.base_classes.transaction import Transaction


def _serialize(record_keeper: RecordKeeper) -> dict[str, Any]:
    return record_keeper.serialize(lambda *args, **kwargs: None)


def _save_and_load(record_keeper: RecordKeeper) -> RecordKeeper:
    """Saves and loads the RecordKeeper and checks that saving the result again
    gives the same data. This cannot detect data which is never saved, so the tests
    must also check the attributes of the loaded objects."""

    serialized = _serialize(record_keeper)
    encoded = json.dumps(serialized, cls=CustomJSONEncoder)
    data = json.loads(encoded, cls=CustomJSONDecoder)
    decoded = RecordKeeper.deserialize(data, lambda *args, **kwargs: None)
    assert _serialize(decoded) == serialized
    return decoded


def _get_transaction(record_keeper: RecordKeeper, description: str) -> Transaction:
    (transaction,) = (
        transaction
        for transaction in record_keeper.transactions
        if transaction.description == description
    )
    return transaction


def _get_names(attributes_: Iterable[Attribute | Category]) -> list[str]:
    return [attribute.name for attribute in attributes_]


def test_invalid_object() -> None:
    with pytest.raises(TypeError, match=r"not JSON serializable"):
        json.dumps(object, cls=CustomJSONEncoder)


def test_datetime() -> None:
    dt = datetime.now(user_settings.settings.time_zone).replace(microsecond=0)
    serialized = json.dumps(dt, cls=CustomJSONEncoder).strip('"')
    decoded = datetime.fromisoformat(serialized)
    assert decoded == dt


def test_currency() -> None:
    currency = Currency("CZK", 2)
    serialized = json.dumps(currency, cls=CustomJSONEncoder)
    decoded = json.loads(serialized, cls=CustomJSONDecoder)
    assert decoded == currency


def test_record_keeper_currencies_exchange_rates() -> None:
    record_keeper = RecordKeeper()
    record_keeper.add_currency("CZK", 2)
    record_keeper.add_currency("EUR", 3)
    record_keeper.add_currency("USD", 4)
    record_keeper.set_base_currency("EUR")
    record_keeper.add_exchange_rate("EUR", "CZK")
    record_keeper.add_exchange_rate("USD", "EUR")
    rates = {
        date(2024, 1, 2): Decimal("24.725"),
        date(2024, 1, 1): Decimal("24.7"),
        date(2024, 6, 1): Decimal("25.123456789"),
    }
    for date_, rate in rates.items():
        record_keeper.get_exchange_rate("EUR/CZK").set_rate(date_, rate)

    decoded = _save_and_load(record_keeper)

    assert [(currency.code, currency.decimals) for currency in decoded.currencies] == [
        ("CZK", 2),
        ("EUR", 3),
        ("USD", 4),
    ]
    assert decoded.base_currency == decoded.get_currency("EUR")
    assert [str(rate) for rate in decoded.exchange_rates] == ["EUR/CZK", "USD/EUR"]
    assert decoded.exchange_rates[0].rate_history == rates
    assert decoded.exchange_rates[0].latest_rate == Decimal("25.123456789")
    assert decoded.exchange_rates[1].rate_history == {}


def test_record_keeper_account_groups() -> None:
    record_keeper = RecordKeeper()
    record_keeper.add_account_group("A1")
    record_keeper.add_account_group("A1/A2")
    record_keeper.add_account_group("A1/B2")
    record_keeper.add_account_group("A1/C2")
    record_keeper.add_account_group("A1/D2")
    record_keeper.add_account_group("A1/A2/A3")
    record_keeper.add_account_group("B1")
    record_keeper.add_account_group("C1")

    decoded = _save_and_load(record_keeper)

    assert {group.path for group in decoded.account_groups} == {
        "A1",
        "A1/A2",
        "A1/B2",
        "A1/C2",
        "A1/D2",
        "A1/A2/A3",
        "B1",
        "C1",
    }
    assert [item.path for item in decoded.root_account_items] == ["A1", "B1", "C1"]


def test_record_keeper_accounts() -> None:
    record_keeper = RecordKeeper()
    record_keeper.add_currency("CZK", 2)
    record_keeper.add_currency("EUR", 2)
    record_keeper.add_account_group("Security Accounts", None)
    record_keeper.add_account_group("Cash Accounts", None)
    record_keeper.add_cash_account(
        "Cash Accounts/CZK Account", "CZK", "1234.56", IBANS_VALID[0]
    )
    record_keeper.add_cash_account("Cash Accounts/EUR Account", "EUR", 0, "")
    record_keeper.add_security_account("Security Accounts/Degiro")
    record_keeper.add_cash_account("Wallet", "EUR", 50, "")

    decoded = _save_and_load(record_keeper)

    assert {account.path: account.uuid for account in decoded.accounts} == {
        account.path: account.uuid for account in record_keeper.accounts
    }
    assert [item.path for item in decoded.root_account_items] == [
        "Security Accounts",
        "Cash Accounts",
        "Wallet",
    ]
    assert [account.path for account in decoded.security_accounts] == [
        "Security Accounts/Degiro"
    ]
    assert {
        account.path: (
            account.currency.code,
            account.initial_balance.value_rounded,
            account.iban,
        )
        for account in decoded.cash_accounts
    } == {
        "Cash Accounts/CZK Account": (
            "CZK",
            Decimal("1234.56"),
            IBANS_VALID[0].replace(" ", ""),
        ),
        "Cash Accounts/EUR Account": ("EUR", Decimal(0), ""),
        "Wallet": ("EUR", Decimal(50), ""),
    }


def test_record_keeper_invalid_account_datatype() -> None:
    record_keeper = RecordKeeper()
    dictionary = {"datatype": "not a valid Account sub-class"}
    with pytest.raises(ValueError, match=r"Unexpected 'datatype' value."):
        record_keeper._deserialize_accounts([dictionary], None, None)


def test_record_keeper_invalid_root_account_item_datatype() -> None:
    record_keeper = RecordKeeper()
    dictionary = {"datatype": "not a valid Account sub-class"}
    with pytest.raises(ValueError, match=r"Unexpected 'datatype' value."):
        record_keeper._deserialize_root_account_items([dictionary], None, None)


def test_record_keeper_securities() -> None:
    record_keeper = RecordKeeper()
    record_keeper.add_currency("CZK", 2)
    record_keeper.add_currency("EUR", 2)
    record_keeper.add_security("iShares MSCI All World", "IWDA.AS", "ETF", "EUR", 1)
    record_keeper.add_security(
        "ČSOB Dynamický penzijní fond", "", "Pension Fund", "CZK", 4
    )
    prices = {
        date(2024, 1, 2): Decimal("90.1234"),
        date(2024, 1, 1): Decimal("89.5"),
    }
    security = record_keeper.get_security_by_name("iShares MSCI All World")
    for date_, price in prices.items():
        security.set_price(date_, CashAmount(price, security.currency))

    decoded = _save_and_load(record_keeper)

    assert [
        (
            security.uuid,
            security.name,
            security.symbol,
            security.type_,
            security.currency.code,
            security.shares_decimals,
        )
        for security in decoded.securities
    ] == [
        (
            record_keeper.securities[0].uuid,
            "iShares MSCI All World",
            "IWDA.AS",
            "ETF",
            "EUR",
            1,
        ),
        (
            record_keeper.securities[1].uuid,
            "ČSOB Dynamický penzijní fond",
            "",
            "Pension Fund",
            "CZK",
            4,
        ),
    ]
    assert dict(decoded.securities[0].decimal_price_history_pairs) == prices
    assert decoded.securities[0].price.value_normalized == Decimal("90.1234")
    assert decoded.securities[1].price_history == {}


@given(
    tags=st.lists(attributes(AttributeType.TAG), min_size=1, max_size=5),
    payees=st.lists(attributes(AttributeType.PAYEE), min_size=1, max_size=5),
)
def test_record_keeper_tags_and_payees(
    tags: list[Attribute], payees: list[Attribute]
) -> None:
    record_keeper = RecordKeeper()
    record_keeper._tags = tags
    record_keeper._payees = payees

    decoded = _save_and_load(record_keeper)

    assert _get_names(decoded.tags) == sorted(_get_names(tags))
    assert _get_names(decoded.payees) == sorted(_get_names(payees))
    assert all(tag.type_ == AttributeType.TAG for tag in decoded.tags)
    assert all(payee.type_ == AttributeType.PAYEE for payee in decoded.payees)


def test_record_keeper_categories() -> None:
    record_keeper = RecordKeeper()
    record_keeper.add_category("Salary", CategoryType.INCOME)
    record_keeper.add_category("Food", CategoryType.EXPENSE)
    record_keeper.add_category("Food/Groceries")
    record_keeper.add_category("Food/Eating out")
    record_keeper.add_category("Housing", CategoryType.EXPENSE)
    record_keeper.add_category("Housing/Rent")
    record_keeper.add_category("Housing/Electricity")
    record_keeper.add_category("Housing/Water")
    record_keeper.add_category("Food/Work lunch")
    record_keeper.add_category("Splitting costs", CategoryType.DUAL_PURPOSE)

    decoded = _save_and_load(record_keeper)

    assert {category.path: category.type_ for category in decoded.categories} == {
        "Salary": CategoryType.INCOME,
        "Food": CategoryType.EXPENSE,
        "Food/Groceries": CategoryType.EXPENSE,
        "Food/Eating out": CategoryType.EXPENSE,
        "Food/Work lunch": CategoryType.EXPENSE,
        "Housing": CategoryType.EXPENSE,
        "Housing/Rent": CategoryType.EXPENSE,
        "Housing/Electricity": CategoryType.EXPENSE,
        "Housing/Water": CategoryType.EXPENSE,
        "Splitting costs": CategoryType.DUAL_PURPOSE,
    }
    assert _get_names(decoded.root_income_categories) == ["Salary"]
    assert _get_names(decoded.root_expense_categories) == ["Food", "Housing"]
    assert _get_names(decoded.root_dual_purpose_categories) == ["Splitting costs"]


def _get_record_keeper_with_all_transaction_types() -> RecordKeeper:
    """The description of each transaction says what it is."""

    record_keeper = RecordKeeper()
    record_keeper.add_currency("CZK", 2)
    record_keeper.add_currency("EUR", 2)
    record_keeper.add_exchange_rate("EUR", "CZK")
    record_keeper.get_exchange_rate("EUR/CZK").set_rate(date(2024, 1, 1), 25)
    record_keeper.add_security("Fund", "FUND", "Pension Fund", "CZK", 2)
    record_keeper.add_account_group("Bank", None)
    record_keeper.add_cash_account("Bank/CZK", "CZK", 15000, "")
    record_keeper.add_cash_account("Bank/EUR", "EUR", 0, "")
    record_keeper.add_security_account("Fund A", None)
    record_keeper.add_security_account("Fund B", None)

    def get_datetime(day: int) -> datetime:
        time_zone = user_settings.settings.time_zone
        return datetime(2024, 1, day, 12, 34, 56, tzinfo=time_zone)

    record_keeper.add_cash_transaction(
        "expense",
        get_datetime(1),
        CashTransactionType.EXPENSE,
        "Bank/CZK",
        "Shop",
        [("Food/Groceries", Decimal(1000)), ("Electronics", Decimal(500))],
        [("Split", Decimal(500)), ("Shared", Decimal(1500))],
    )
    record_keeper.add_refund(
        "refund",
        get_datetime(2),
        _get_transaction(record_keeper, "expense").uuid,
        "Bank/CZK",
        "Refunder",
        [("Food/Groceries", Decimal(0)), ("Electronics", Decimal("100.5"))],
        [("Split", Decimal("50.25")), ("Shared", Decimal("100.5"))],
    )
    record_keeper.add_cash_transaction(
        "income",
        get_datetime(3),
        CashTransactionType.INCOME,
        "Bank/CZK",
        "Employer",
        [("Salary", Decimal(20000))],
        [],
    )
    record_keeper.add_cash_transfer(
        "cash transfer", get_datetime(4), "Bank/CZK", "Bank/EUR", 1000, 40, ["Move"]
    )
    for day, type_, shares, amount_per_share in (
        (5, SecurityTransactionType.BUY, 1000, "1.7"),
        (6, SecurityTransactionType.SELL, "10.25", "1.8"),
        (7, SecurityTransactionType.DIVIDEND, 5, "0.12"),
    ):
        record_keeper.add_security_transaction(
            type_.name.lower(),
            get_datetime(day),
            type_,
            "Fund",
            shares,
            amount_per_share,
            "Fund A",
            "Bank/CZK",
            [type_.name],
        )
    record_keeper.add_security_transfer(
        "security transfer",
        get_datetime(8),
        "Fund",
        "0.75",
        "Fund A",
        "Fund B",
        ["Move"],
    )
    # creation times have no fractions of a second, so a lost one could look the same
    for transaction in record_keeper.transactions:
        transaction._datetime_created -= timedelta(days=100)
    return record_keeper


def test_record_keeper_duplicate_transaction() -> None:
    """A file which contains the same transaction twice cannot be loaded."""
    data = _serialize(_get_record_keeper_with_all_transaction_types())
    data["transactions"].append(data["transactions"][0])
    encoded = json.dumps(data, cls=CustomJSONEncoder)

    with pytest.raises(AlreadyExistsError):
        RecordKeeper.deserialize(
            json.loads(encoded, cls=CustomJSONDecoder), lambda _: None
        )


def test_record_keeper_transactions() -> None:
    record_keeper = _get_record_keeper_with_all_transaction_types()

    decoded = _save_and_load(record_keeper)

    assert [transaction.description for transaction in decoded.transactions] == [
        "security transfer",
        "dividend",
        "sell",
        "buy",
        "cash transfer",
        "income",
        "refund",
        "expense",
    ]
    for original in record_keeper.transactions:
        transaction = _get_transaction(decoded, original.description)
        assert type(transaction) is type(original)
        assert transaction.uuid == original.uuid
        assert transaction.datetime_ == original.datetime_
        assert transaction.datetime_created == original.datetime_created
        assert sorted(_get_names(transaction.tags)) == sorted(_get_names(original.tags))


def test_record_keeper_cash_transactions_and_refunds() -> None:
    """Cash transactions and their refunds keep all their values."""

    record_keeper = _get_record_keeper_with_all_transaction_types()

    decoded = _save_and_load(record_keeper)

    expense = _get_transaction(decoded, "expense")
    refund = _get_transaction(decoded, "refund")
    income = _get_transaction(decoded, "income")
    assert isinstance(expense, CashTransaction)
    assert isinstance(refund, RefundTransaction)
    assert isinstance(income, CashTransaction)

    assert expense.type_ == CashTransactionType.EXPENSE
    assert income.type_ == CashTransactionType.INCOME
    assert refund.refunded_transaction is expense
    assert expense.refunds == (refund,)

    def get_values(
        transaction: CashTransaction | RefundTransaction,
    ) -> tuple[str, str, dict[str, Decimal], dict[str, Decimal]]:
        return (
            transaction.account.path,
            transaction.payee.name,
            {
                category.path: amount.value_normalized
                for category, amount in transaction.category_amount_pairs
            },
            {
                tag.name: amount.value_normalized
                for tag, amount in transaction.tag_amount_pairs
            },
        )

    assert get_values(expense) == (
        "Bank/CZK",
        "Shop",
        {"Food/Groceries": Decimal(1000), "Electronics": Decimal(500)},
        {"Split": Decimal(500), "Shared": Decimal(1500)},
    )
    assert get_values(refund) == (
        "Bank/CZK",
        "Refunder",
        {"Food/Groceries": Decimal(0), "Electronics": Decimal("100.5")},
        {"Split": Decimal("50.25"), "Shared": Decimal("100.5")},
    )
    assert get_values(income) == (
        "Bank/CZK",
        "Employer",
        {"Salary": Decimal(20000)},
        {},
    )


def test_record_keeper_transfers_and_security_transactions() -> None:
    """Transfers and security transactions keep all their values."""

    record_keeper = _get_record_keeper_with_all_transaction_types()

    decoded = _save_and_load(record_keeper)

    cash_transfer = _get_transaction(decoded, "cash transfer")
    assert isinstance(cash_transfer, CashTransfer)
    assert cash_transfer.sender.path == "Bank/CZK"
    assert cash_transfer.recipient.path == "Bank/EUR"
    assert cash_transfer.amount_sent == CashAmount(1000, decoded.get_currency("CZK"))
    assert cash_transfer.amount_received == CashAmount(40, decoded.get_currency("EUR"))

    for type_, shares, amount_per_share in (
        (SecurityTransactionType.BUY, Decimal(1000), Decimal("1.7")),
        (SecurityTransactionType.SELL, Decimal("10.25"), Decimal("1.8")),
        (SecurityTransactionType.DIVIDEND, Decimal(5), Decimal("0.12")),
    ):
        transaction = _get_transaction(decoded, type_.name.lower())
        assert isinstance(transaction, SecurityTransaction)
        assert transaction.type_ == type_
        assert transaction.security is decoded.securities[0]
        assert transaction.shares == shares
        assert transaction.amount_per_share.value_normalized == amount_per_share
        assert transaction.security_account.path == "Fund A"
        assert transaction.cash_account.path == "Bank/CZK"

    security_transfer = _get_transaction(decoded, "security transfer")
    assert isinstance(security_transfer, SecurityTransfer)
    assert security_transfer.security is decoded.securities[0]
    assert security_transfer.shares == Decimal("0.75")
    assert security_transfer.sender.path == "Fund A"
    assert security_transfer.recipient.path == "Fund B"


def test_record_keeper_balances() -> None:
    """Account balances are the same after saving and loading."""

    record_keeper = _get_record_keeper_with_all_transaction_types()

    decoded = _save_and_load(record_keeper)

    czk = decoded.get_currency("CZK")
    # 15000 - 1500 + 100.5 + 20000 - 1000 - 1000*1.7 + 10.25*1.8 + 5*0.12
    assert decoded.get_account("Bank/CZK", CashAccount).get_balance(czk) == CashAmount(
        "30919.55", czk
    )
    # 40 EUR at 25 CZK/EUR
    assert decoded.get_account("Bank/EUR", CashAccount).get_balance(czk) == CashAmount(
        1000, czk
    )
    assert {
        account.path: list(account.securities.values())
        for account in decoded.security_accounts
    } == {"Fund A": [Decimal(989)], "Fund B": [Decimal("0.75")]}


def test_record_keeper_refund_at_the_time_of_its_expense(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A refund saved before the expense it refunds can be loaded."""

    # transactions with the same time are saved in the order of their UUIDs, so
    # descending UUIDs save the refund before the refunded expense
    uuids = (UUID(int=i) for i in range(1000, 0, -1))
    monkeypatch.setattr("src.models.mixins.uuid_mixin.uuid4", lambda: next(uuids))
    record_keeper = RecordKeeper()
    record_keeper.add_currency("CZK", 2)
    record_keeper.add_cash_account("Cash", "CZK", 1000, "")
    midnight = datetime(2024, 1, 1, tzinfo=user_settings.settings.time_zone)
    pairs = [("Food", Decimal(100))]
    record_keeper.add_cash_transaction(
        "expense", midnight, CashTransactionType.EXPENSE, "Cash", "Shop", pairs, []
    )
    expense = _get_transaction(record_keeper, "expense")
    record_keeper.add_refund(
        "refund", midnight, expense.uuid, "Cash", "Shop", pairs, []
    )
    saved_transactions = _serialize(record_keeper)["transactions"]
    assert [item["description"] for item in saved_transactions] == ["refund", "expense"]

    decoded = _save_and_load(record_keeper)

    refund = _get_transaction(decoded, "refund")
    assert isinstance(refund, RefundTransaction)
    assert refund.refunded_transaction is _get_transaction(decoded, "expense")


def test_record_keeper_transactions_invalid_datatype() -> None:
    record_keeper = RecordKeeper()
    transaction_dict = {"datatype": "invalid type!"}
    with pytest.raises(ValueError, match=r"Unexpected 'datatype' value."):
        record_keeper._deserialize_transactions(
            [transaction_dict],
            None,
            None,
            None,
            None,
            None,
            None,
            lambda *args, **kwargs: None,
        )


def test_user_settings(tmp_path: Path) -> None:
    settings = UserSettings()
    settings.time_zone = ZoneInfo("Asia/Tokyo")
    settings.logs_max_size_bytes = 123
    settings.backups_max_size_bytes = 456
    settings.backup_paths = [tmp_path]
    settings.general_date_format = "%Y-%m-%d"
    settings.transaction_date_format = "%d/%m/%Y"
    settings.exchange_rate_decimals = 7
    settings.amount_per_share_decimals = 5
    settings.number_format = NumberFormat.SEP_SPACE_DECIMAL_COMMA
    settings.check_for_updates_on_startup = False
    settings.transaction_table_column_order = tuple(reversed(TransactionTableColumn))
    # a setting left at its default would pass even if it was not saved
    default_data = UserSettings().serialize()
    unchanged = {
        key for key, value in settings.serialize().items() if value == default_data[key]
    }
    assert unchanged == {"datatype"}

    decoded = json.loads(
        json.dumps(settings, cls=CustomJSONEncoder), cls=CustomJSONDecoder
    )

    assert isinstance(decoded, UserSettings)
    assert decoded.time_zone == ZoneInfo("Asia/Tokyo")
    assert decoded.logs_max_size_bytes == 123
    assert decoded.backups_max_size_bytes == 456
    assert tuple(decoded.backup_paths) == (tmp_path,)
    assert decoded.general_date_format == "%Y-%m-%d"
    assert decoded.transaction_date_format == "%d/%m/%Y"
    assert decoded.exchange_rate_decimals == 7
    assert decoded.amount_per_share_decimals == 5
    assert decoded.number_format == NumberFormat.SEP_SPACE_DECIMAL_COMMA
    assert decoded.check_for_updates_on_startup is False
    assert decoded.transaction_table_column_order == tuple(
        reversed(TransactionTableColumn)
    )


settings_json = r"""{
  "datatype": "UserSettings",
  "time_zone": "Europe/Prague",
  "logs_max_size_bytes": 1000000,
  "backups_max_size_bytes": 100000000,
  "backup_paths": [
    "D:\\Coding\\Kapytal\\saved_data\\backups"
  ]
}"""


def test_user_settings_missing_keys() -> None:
    decoded = json.loads(settings_json, cls=CustomJSONDecoder)
    assert isinstance(decoded, UserSettings)
    assert decoded.general_date_format == "%d.%m.%Y"
    assert decoded.transaction_date_format == "%d.%m.%Y"
    assert decoded.exchange_rate_decimals == 4
    assert decoded.amount_per_share_decimals == 4
    assert decoded.number_format == NumberFormat.SEP_NONE_DECIMAL_POINT
    assert decoded.check_for_updates_on_startup is True


def test_record_keeper_with_extra_data() -> None:
    record_keeper = RecordKeeper()
    serialized = record_keeper.serialize(lambda *args, **kwargs: None)
    data = {
        "version": "0.0.0",
        "datetime_saved": datetime.now(user_settings.settings.time_zone),
        "data": record_keeper.serialize(lambda *args, **kwargs: None),
    }
    serialized = json.dumps(data, cls=CustomJSONEncoder)
    decoded = json.loads(serialized, cls=CustomJSONDecoder)
    decoded = RecordKeeper.deserialize(
        decoded["data"],
        lambda *args, **kwargs: None,
    )

    assert isinstance(decoded, RecordKeeper)


def test_record_keeper_transaction_tags() -> None:
    record_keeper = RecordKeeper()
    record_keeper.add_currency("CZK", 2)
    record_keeper.add_cash_account("Cash A", "CZK", 1000, "")
    record_keeper.add_cash_account("Cash B", "CZK", 0, "")
    record_keeper.add_security_account("Securities A")
    record_keeper.add_security_account("Securities B")
    record_keeper.add_security("Security", "SEC", "ETF", "CZK", 1)
    now = datetime.now(user_settings.settings.time_zone)
    record_keeper.add_cash_transfer(
        "transfer", now, "Cash A", "Cash B", 100, 100, ["b", "a"]
    )
    record_keeper.add_security_transaction(
        "buy",
        now,
        SecurityTransactionType.BUY,
        "Security",
        10,
        1,
        "Securities A",
        "Cash A",
        ["b", "a"],
    )
    record_keeper.add_security_transfer(
        "move", now, "Security", 1, "Securities A", "Securities B", ["b", "a"]
    )

    decoded = _save_and_load(record_keeper)

    assert len(decoded.transactions) == 3
    for transaction in decoded.transactions:
        assert sorted(tag.name for tag in transaction.tags) == ["a", "b"]
        assert transaction.serialize()["tag_names"] == ["a", "b"]


def test_record_keeper_child_order() -> None:
    record_keeper = RecordKeeper()
    record_keeper.add_currency("CZK", 2)
    record_keeper.add_account_group("Group")
    record_keeper.add_security_account("Group/D")
    record_keeper.add_account_group("Group/C")
    record_keeper.add_cash_account("Group/B", "CZK", 0, "")
    record_keeper.add_account_group("Group/A")
    record_keeper.add_category("Category", CategoryType.EXPENSE)
    for name in ("C", "B", "A"):
        record_keeper.add_category(f"Category/{name}", CategoryType.EXPENSE)

    decoded = _save_and_load(record_keeper)

    group = next(group for group in decoded.account_groups if group.path == "Group")
    assert [child.name for child in group.children] == ["D", "C", "B", "A"]
    category = next(item for item in decoded.categories if item.path == "Category")
    assert [child.name for child in category.children] == ["C", "B", "A"]
