from unittest.mock import Mock

import pytest
from PyQt6.QtCore import QModelIndex, QSortFilterProxyModel
from PyQt6.QtWidgets import QWidget
from src.view_models.account_tree_model import AccountTreeModel
from src.views.widgets.account_tree_widget import AccountTreeWidget
from tests.models.test_record_keeper import (
    get_preloaded_record_keeper_with_various_transactions,
)
from tests.view_models.get_rows import SORT_ROLE, get_headers, get_rows
lazy from pytestqt.modeltest import ModelTester
lazy from pytestqt.qtbot import QtBot
lazy from src.models.record_keeper import RecordKeeper


def test_account_tree_model(qtbot: QtBot, qtmodeltester: ModelTester) -> None:
    parent = QWidget()
    qtbot.add_widget(parent)
    tree_view = AccountTreeWidget(parent).treeView
    record_keeper = get_preloaded_record_keeper_with_various_transactions()
    proxy = QSortFilterProxyModel(parent)
    model = AccountTreeModel(
        view=tree_view,
        proxy=proxy,
    )
    model.load_data(record_keeper.account_items, record_keeper.base_currency)

    assert model.rowCount(QModelIndex()) > 0
    qtmodeltester.check(model)


def test_contents(record_keeper: RecordKeeper) -> None:
    """The tree shows balances in the native currency and in the base currency."""

    model = AccountTreeModel(Mock(), Mock())
    model.load_data(record_keeper.account_items, record_keeper.base_currency)

    assert get_headers(model) == ["Name", "Native Balance", "Base Balance", ""]
    assert get_rows(model) == [
        ["Bank", None, "11,116.00 CZK", None],
        ["Crowns", "", "8,100.00 CZK", None],
        ["Euros", "116.00 EUR", "3,016.00 CZK", None],
        ["Broker", "60.00 EUR", "1,560.00 CZK", None],
        ["Broker 2", "36.00 EUR", "936.00 CZK", None],
    ]
    assert get_rows(model, SORT_ROLE) == [
        ["Bank", None, 11116.0, None],
        ["Crowns", 8100.0, 8100.0, None],
        ["Euros", 116.0, 3016.0, None],
        ["Broker", 60.0, 1560.0, None],
        ["Broker 2", 36.0, 936.0, None],
    ]


@pytest.mark.xfail(strict=True, reason="03-B6")
def test_native_balance_of_group_with_second_currency(
    record_keeper: RecordKeeper,
) -> None:
    """A group has no native balance after an account in another currency is added."""

    record_keeper.add_account_group("Group")
    record_keeper.add_cash_account("Group/Euros", "EUR", 5, "")
    model = AccountTreeModel(Mock(), Mock())
    model.load_data(record_keeper.account_items, record_keeper.base_currency)
    assert ["Group", "5.00 EUR", "130.00 CZK", None] in get_rows(model)

    record_keeper.add_cash_account("Group/Crowns", "CZK", 10, "")
    model.load_data(record_keeper.account_items, record_keeper.base_currency)
    assert ["Group", None, "140.00 CZK", None] in get_rows(model)


@pytest.mark.parametrize(
    ("group", "expected"),
    [
        ("Savings", ["Savings/Cash", "Savings/Stocks"]),
        pytest.param(
            "Bank",
            ["Bank/Cash", "Bank/Stocks"],
            marks=pytest.mark.xfail(strict=True, reason="03-B7"),
        ),
    ],
)
def test_check_all_accounts_below(
    group: str, expected: list[str], record_keeper_similar_groups: RecordKeeper
) -> None:
    """Only accounts of the group are checked, not of a group with a similar name."""

    record_keeper = record_keeper_similar_groups
    model = AccountTreeModel(Mock(), Mock())
    model.load_data(record_keeper.account_items, record_keeper.base_currency)
    model.set_check_state_all(checked=False)

    account_group = next(g for g in record_keeper.account_groups if g.path == group)
    model.check_all_cash_accounts_below(account_group)
    assert {a.path for a in model.get_checked_accounts()} == set(expected[:1])
    model.check_all_security_accounts_below(account_group)
    assert {a.path for a in model.get_checked_accounts()} == set(expected)
