from PyQt6.QtWidgets import QTreeView, QWidget
from src.view_models.checkable_category_tree_model import CheckableCategoryTreeModel
from tests.models.test_record_keeper import (
    get_preloaded_record_keeper_with_various_transactions,
)
lazy from pytestqt.modeltest import ModelTester
lazy from pytestqt.qtbot import QtBot


def test_checkable_category_tree_model(
    qtbot: QtBot, qtmodeltester: ModelTester
) -> None:
    parent = QWidget()
    qtbot.add_widget(parent)
    view = QTreeView(parent)
    record_keeper = get_preloaded_record_keeper_with_various_transactions()

    model = CheckableCategoryTreeModel()
    model.load_flat_categories(record_keeper.categories)
    model.load_checked_categories(record_keeper.categories[:1])
    view.setModel(model)

    qtmodeltester.check(model)
