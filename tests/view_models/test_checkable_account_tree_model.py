from unittest.mock import Mock

import pytest
from PyQt6.QtCore import QModelIndex, QSortFilterProxyModel, Qt
from PyQt6.QtWidgets import QTreeView, QWidget
from src.models.model_objects.cash_objects import CashAccount
from src.view_models.checkable_account_tree_model import CheckableAccountTreeModel
from tests.models.test_record_keeper import (
    get_preloaded_record_keeper_with_various_transactions,
)
from tests.view_models.get_rows import get_rows
lazy from pytestqt.modeltest import ModelTester
lazy from pytestqt.qtbot import QtBot
lazy from src.models.record_keeper import RecordKeeper

CHECKED, PARTIALLY, UNCHECKED = (
    Qt.CheckState.Checked,
    Qt.CheckState.PartiallyChecked,
    Qt.CheckState.Unchecked,
)


def test_checkable_account_tree_model(qtbot: QtBot, qtmodeltester: ModelTester) -> None:
    parent = QWidget()
    qtbot.add_widget(parent)
    view = QTreeView(parent)
    record_keeper = get_preloaded_record_keeper_with_various_transactions()

    proxy = QSortFilterProxyModel(parent)
    model = CheckableAccountTreeModel(
        tree_view=view,
        proxy=proxy,
    )
    model.load_flat_items(record_keeper.account_items)
    model.load_checked_accounts(record_keeper.accounts[:1])
    proxy.setSourceModel(model)
    view.setModel(proxy)

    assert model.rowCount(QModelIndex()) > 0
    qtmodeltester.check(model)


def test_contents(record_keeper: RecordKeeper) -> None:
    """A click on an account also changes its group and the other way around. Views are
    notified about every changed row."""

    def click(index: QModelIndex, state: Qt.CheckState) -> list[str]:
        changed.clear()
        model.setData(index, state.value, Qt.ItemDataRole.CheckStateRole)
        return sorted(changed)

    model = CheckableAccountTreeModel(Mock(), Mock())
    model.load_flat_items(record_keeper.account_items)
    changed: list[str] = []
    model.dataChanged.connect(lambda index: changed.append(index.data()))
    assert get_rows(model) == [
        ["Bank"],
        ["Crowns"],
        ["Euros"],
        ["Broker"],
        ["Broker 2"],
    ]

    role = Qt.ItemDataRole.CheckStateRole
    bank = model.index(0, 0, QModelIndex())
    model.load_checked_accounts([record_keeper.get_account("Bank/Euros", CashAccount)])
    states = [[PARTIALLY], [UNCHECKED], [CHECKED], [UNCHECKED], [UNCHECKED]]
    assert get_rows(model, role) == states

    assert click(model.index(0, 0, bank), CHECKED) == ["Bank", "Crowns"]
    states = [[CHECKED], [CHECKED], [CHECKED], [UNCHECKED], [UNCHECKED]]
    assert get_rows(model, role) == states
    assert [account.path for account in model.checked_accounts] == [
        "Bank/Crowns",
        "Bank/Euros",
    ]

    assert click(bank, UNCHECKED) == ["Bank", "Crowns", "Euros"]
    assert get_rows(model, role) == [[UNCHECKED]] * 5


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
def test_select_all_accounts_below(
    group: str, expected: list[str], record_keeper_similar_groups: RecordKeeper
) -> None:
    """Only accounts of the group are checked, not of a group with a similar name."""

    record_keeper = record_keeper_similar_groups
    model = CheckableAccountTreeModel(Mock(), Mock())
    model.load_flat_items(record_keeper.account_items)
    model.unselect_all()

    account_group = next(g for g in record_keeper.account_groups if g.path == group)
    model.select_all_cash_accounts_below(account_group)
    assert [account.path for account in model.checked_accounts] == expected[:1]
    model.select_all_security_accounts_below(account_group)
    assert [account.path for account in model.checked_accounts] == expected
