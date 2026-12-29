from PyQt6.QtCore import QSortFilterProxyModel
from PyQt6.QtWidgets import QTreeView, QWidget
from src.view_models.checkable_account_tree_model import CheckableAccountTreeModel
from tests.models.test_record_keeper import (
    get_preloaded_record_keeper_with_various_transactions,
)
lazy from pytestqt.modeltest import ModelTester
lazy from pytestqt.qtbot import QtBot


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

    qtmodeltester.check(model)
