from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any
lazy from collections.abc import Callable
lazy from uuid import UUID

import pytest
from src.models.custom_exceptions import AlreadyExistsError, InvalidOperationError
from src.models.model_objects.attributes import AttributeType, CategoryType
from src.models.model_objects.cash_objects import CashTransactionType
from src.models.record_keeper import RecordKeeper
from src.models.user_settings import user_settings

DATETIME = datetime(2024, 1, 1, tzinfo=user_settings.settings.time_zone)


@pytest.fixture
def record_keeper() -> RecordKeeper:
    """The first expense has two refunds. The others have none."""

    rk = RecordKeeper()
    rk.add_currency("CZK", 2)
    rk.add_account_group("Group")
    rk.add_cash_account("Group/Bank", "CZK", 1000, "")
    rk.add_security("First", "AAA", "ETF", "CZK", 0)
    rk.add_security("Second", "BBB", "ETF", "CZK", 0)
    rk.add_category("Food", CategoryType.EXPENSE)
    rk.add_category("Food/Bread", CategoryType.EXPENSE)
    rk.add_category("Salary", CategoryType.INCOME)
    for day in range(6):
        rk.add_cash_transaction(
            f"expense {day}",
            DATETIME + timedelta(days=day),
            CashTransactionType.EXPENSE,
            "Group/Bank",
            "Shop",
            [("Food", Decimal(100))],
            [("Tag", Decimal(100))],
        )
    for amount in (20, 30):
        rk.add_refund(
            f"refund {amount}",
            DATETIME + timedelta(days=10),
            rk.cash_transactions[0].uuid,
            "Group/Bank",
            "Shop",
            [("Food", Decimal(amount))],
            [("Tag", Decimal(amount))],
        )
    return rk


def _get_data(rk: RecordKeeper) -> dict[str, Any]:
    """Returns everything that is saved, and what is derived from it."""

    data = rk.serialize(lambda _: None)
    data["descriptions"] = sorted(rk.descriptions)
    data["children"] = {c.path: [str(x) for x in c.children] for c in rk.categories}
    data["balances"] = [
        str(account.get_balance(rk.get_currency("CZK"))) for account in rk.cash_accounts
    ]
    return data


def _uuids(rk: RecordKeeper) -> list[UUID]:
    return [transaction.uuid for transaction in rk.cash_transactions]


def _add_transaction(
    rk: RecordKeeper, category: str = "Food", tag: str = "Tag", tag_amount: int = 1
) -> None:
    rk.add_cash_transaction(
        "new",
        DATETIME,
        CashTransactionType.EXPENSE,
        "Group/Bank",
        "New Payee",
        [(category, Decimal(100))],
        [("New Tag", Decimal(100)), (tag, Decimal(tag_amount))],
    )


def _edit_transactions(rk: RecordKeeper, category: str, amount: int) -> None:
    rk.edit_cash_transactions(
        _uuids(rk)[1:],
        description="new",
        payee_name="New Payee",
        category_path_amount_pairs=[(category, Decimal(amount))],
        tag_name_amount_pairs=[("New Tag", Decimal(200))],
    )


def _add_refund(rk: RecordKeeper, amount: int) -> None:
    rk.add_refund(
        "new",
        DATETIME + timedelta(days=10),
        _uuids(rk)[1],
        "Group/Bank",
        "New Payee",
        [("Food", Decimal(amount))],
        [("Tag", Decimal(amount))],
    )


def _edit_refunds(rk: RecordKeeper, amount: int) -> None:
    rk.edit_refunds(
        [refund.uuid for refund in rk.refund_transactions],
        description="new",
        payee_name="New Payee",
        category_path_amount_pairs=[("Food", Decimal(amount))],
        tag_name_amount_pairs=[("Tag", Decimal(amount))],
    )


FAILED_OPERATIONS: dict[str, Callable[[RecordKeeper], None]] = {
    "cash account, unknown country of IBAN": lambda rk: rk.edit_cash_account(
        "Group/Bank", "New", 5, "XX6508000000192000145399"
    ),
    "cash account, invalid IBAN": lambda rk: rk.edit_cash_account(
        "Group/Bank", "New", 5, "CZ6508000000192000145398"
    ),
    "cash account, negative balance": lambda rk: rk.edit_cash_account(
        "Group/Bank", "New", -5, "CZ6508000000192000145399"
    ),
    "security, existing symbol": lambda rk: rk.edit_security(
        rk.securities[0].uuid, "New", "BBB", "New Type"
    ),
    "security, invalid symbol": lambda rk: rk.edit_security(
        rk.securities[0].uuid, "New", "?", "New Type"
    ),
    "security, invalid type": lambda rk: rk.edit_security(
        rk.securities[0].uuid, "New", "NEW", ""
    ),
    "category, other type": lambda rk: rk.edit_category("Food/Bread", "Salary/New"),
    "transaction, invalid category": lambda rk: _add_transaction(rk, "New/A/Total"),
    "transaction, invalid subcategory": lambda rk: _add_transaction(rk, "Food/A/Total"),
    "transaction, invalid tag": lambda rk: _add_transaction(rk, "Food/A/B", "x" * 99),
    "transaction, invalid amount": lambda rk: _add_transaction(
        rk, "New", "Tag", tag_amount=101
    ),
    "edited transactions, other type": lambda rk: _edit_transactions(rk, "Salary", 200),
    "edited transactions, invalid amount": lambda rk: _edit_transactions(
        rk, "Food/A/B", 199
    ),
    "refund, invalid amount": lambda rk: _add_refund(rk, 101),
    "edited refunds, invalid amount": lambda rk: _edit_refunds(rk, 101),
    "edited refunds, together too much": lambda rk: _edit_refunds(rk, 60),
    "add tags to refunded": lambda rk: rk.add_tags_to_transactions(
        _uuids(rk), ["New Tag"]
    ),
    "remove tags of refunded": lambda rk: rk.remove_tags_from_transactions(
        _uuids(rk), ["Tag"]
    ),
    "add invalid tag": lambda rk: rk.add_tags_to_transactions(
        _uuids(rk)[1:], ["New Tag", ""]
    ),
    "remove refunded": lambda rk: rk.remove_transactions(_uuids(rk)),
}


@pytest.mark.parametrize("operation", FAILED_OPERATIONS.values(), ids=FAILED_OPERATIONS)
def test_failed_operation_changes_nothing(
    record_keeper: RecordKeeper, operation: Callable[[RecordKeeper], None]
) -> None:
    """The user sees only an error message, so nothing may be changed."""

    before = _get_data(record_keeper)

    with pytest.raises((ValueError, TypeError, InvalidOperationError)):
        operation(record_keeper)

    assert _get_data(record_keeper) == before


def test_transactions_can_be_removed_with_their_refunds(
    record_keeper: RecordKeeper,
) -> None:
    """The order of the removed transactions does not matter."""

    record_keeper.remove_transactions(
        [transaction.uuid for transaction in record_keeper.transactions]
    )

    assert record_keeper.transactions == ()
    assert record_keeper.descriptions == ()


def test_edit_several_refunds(record_keeper: RecordKeeper) -> None:
    """Refunds of the same transaction can be edited together."""

    _edit_refunds(record_keeper, 50)

    assert record_keeper.cash_transactions[0].refunds
    for refund in record_keeper.refund_transactions:
        assert refund.amount.value_normalized == 50
        assert refund.payee is record_keeper.get_or_make_attribute(
            "New Payee", AttributeType.PAYEE
        )
    assert "new" in record_keeper.descriptions
    assert "refund 20" not in record_keeper.descriptions


def test_securities_without_symbol_can_be_edited(record_keeper: RecordKeeper) -> None:
    """Any number of securities can be without a symbol."""

    for security in record_keeper.securities:
        record_keeper.edit_security(security.uuid, symbol="")
    for security in record_keeper.securities:
        record_keeper.edit_security(
            security.uuid, f"New {security.name}", "", security.type_
        )

    names = [security.name for security in record_keeper.securities]
    assert names == ["New First", "New Second"]


def test_symbols_differ_not_only_in_case(record_keeper: RecordKeeper) -> None:
    """Symbols are saved in upper case, so they must be compared in upper case."""

    first, second = record_keeper.securities
    with pytest.raises(AlreadyExistsError, match="symbol='BBB'"):
        record_keeper.edit_security(first.uuid, symbol="bbb")
    record_keeper.edit_security(second.uuid, symbol="bbb")
    assert second.symbol == "BBB"


def test_unknown_country_of_iban(record_keeper: RecordKeeper) -> None:
    """The user is told that the IBAN is not valid."""

    with pytest.raises(ValueError, match="must be a valid IBAN"):
        record_keeper.add_cash_account("New", "CZK", 0, "XX6508000000192000145399")


def test_tags_of_refunded_transactions(record_keeper: RecordKeeper) -> None:
    """The user is told why the tags cannot be changed."""

    with pytest.raises(InvalidOperationError, match="refunded"):
        record_keeper.remove_tags_from_transactions(_uuids(record_keeper), ["Tag"])
