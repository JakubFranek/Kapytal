from unittest.mock import Mock

from PyQt6.QtCore import QModelIndex, QSortFilterProxyModel
from PyQt6.QtWidgets import QListView, QWidget
from src.view_models.simple_list_model import SimpleListModel
from tests.view_models.get_rows import get_rows
lazy from pytestqt.modeltest import ModelTester
lazy from pytestqt.qtbot import QtBot


def test_simple_list_model(qtbot: QtBot, qtmodeltester: ModelTester) -> None:
    parent = QWidget()
    qtbot.add_widget(parent)
    list_view = QListView(parent)
    items = ["a", "b", "c", "d", "e", "f"]
    model = SimpleListModel(view=list_view, proxy=QSortFilterProxyModel())
    model.load_items(items)

    assert model.rowCount(QModelIndex()) > 0
    qtmodeltester.check(model)


def test_contents() -> None:
    """The model shows all items."""

    model = SimpleListModel(Mock(), Mock())
    model.load_items(["a", "c", "b"])
    assert sorted(get_rows(model)) == [["a"], ["b"], ["c"]]
