from unittest.mock import Mock

import pytest
from PyQt6.QtCore import QModelIndex, QSortFilterProxyModel, Qt
from PyQt6.QtWidgets import QWidget
from src.models.record_keeper import RecordKeeper
from src.view_models.account_tree_model import AccountTreeModel
from src.views import icons
from src.views.widgets.account_tree_widget import AccountTreeWidget
from tests.models.test_record_keeper import (
    get_preloaded_record_keeper_with_various_transactions,
)
from tests.view_models.get_rows import SORT_ROLE, get_headers, get_rows
lazy from pytestqt.modeltest import ModelTester
lazy from pytestqt.qtbot import QtBot

CHECKED = Qt.CheckState.Checked
UNCHECKED = Qt.CheckState.Unchecked
PARTIALLY = Qt.CheckState.PartiallyChecked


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


def test_contents_without_some_accounts(record_keeper: RecordKeeper) -> None:
    """If an account is left out, its group does not include it. The group contains
    only one currency then, which has a native balance."""

    items = [item for item in record_keeper.account_items if item.name != "Crowns"]
    model = AccountTreeModel(Mock(), Mock())
    model.load_data(items, record_keeper.base_currency, is_complete=False)

    assert get_rows(model)[:2] == [
        ["Bank", "116.00 EUR", "3,016.00 CZK", None],
        ["Euros", "116.00 EUR", "3,016.00 CZK", None],
    ]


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
        ("Bank", ["Bank/Cash", "Bank/Stocks"]),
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


def test_check_states_of_groups_after_accounts_changed() -> None:
    """The check boxes of groups follow their accounts if some are added, moved or
    removed. An empty group keeps its check box."""

    record_keeper = RecordKeeper()
    record_keeper.add_currency("CZK", 2)
    record_keeper.add_account_group("Empty")
    record_keeper.add_account_group("Outer")
    record_keeper.add_account_group("Outer/Inner")
    record_keeper.add_cash_account("Outer/Inner/Old", "CZK", 0, "")
    model = AccountTreeModel(Mock(), Mock())

    def get_check_states() -> dict[str, Qt.CheckState]:
        model.load_data(record_keeper.account_items, record_keeper.base_currency)
        return {node.path: node.check_state for node in model._node_dict.values()}

    get_check_states()
    model.set_check_state_all(checked=False)
    signal = Mock()
    model.dataChanged.connect(signal)

    record_keeper.add_cash_account("Outer/Inner/New", "CZK", 0, "")
    assert get_check_states() == {
        "Empty": UNCHECKED,
        "Outer": PARTIALLY,
        "Outer/Inner": PARTIALLY,
        "Outer/Inner/Old": UNCHECKED,
        "Outer/Inner/New": CHECKED,
    }

    record_keeper.remove_account("Outer/Inner/Old")
    assert get_check_states() == {
        "Empty": UNCHECKED,
        "Outer": CHECKED,
        "Outer/Inner": CHECKED,
        "Outer/Inner/New": CHECKED,
    }
    signal.assert_not_called()  # the view may not know about the changed rows yet


def test_icon_of_expanded_group(qtbot: QtBot, record_keeper: RecordKeeper) -> None:
    """The folder icon is open if the group is expanded, also in a sorted tree."""

    parent = QWidget()
    qtbot.add_widget(parent)
    tree_view = AccountTreeWidget(parent).treeView
    proxy = QSortFilterProxyModel(parent)
    model = AccountTreeModel(tree_view, proxy)
    model.load_data(record_keeper.account_items, record_keeper.base_currency)
    proxy.setSourceModel(model)
    tree_view.setModel(proxy)
    proxy.sort(0, Qt.SortOrder.DescendingOrder)
    bank = proxy.index(proxy.rowCount() - 1, 0)
    assert bank.data() == "Bank"

    def get_icon_key() -> int:
        return bank.data(Qt.ItemDataRole.DecorationRole).cacheKey()

    assert get_icon_key() == icons.folder_closed.cacheKey()
    tree_view.expand(bank)
    assert get_icon_key() == icons.folder_open.cacheKey()
