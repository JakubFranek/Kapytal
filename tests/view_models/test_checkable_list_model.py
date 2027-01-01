from unittest.mock import Mock

from PyQt6.QtCore import QModelIndex, QSortFilterProxyModel, Qt
from PyQt6.QtWidgets import QListView, QWidget
from src.view_models.checkable_list_model import CheckableListModel
from tests.view_models.get_rows import get_rows
lazy from pytestqt.modeltest import ModelTester
lazy from pytestqt.qtbot import QtBot


def test_checkable_list_model(qtbot: QtBot, qtmodeltester: ModelTester) -> None:
    parent = QWidget()
    qtbot.add_widget(parent)
    list_view = QListView(parent)
    items = ["a", "b", "c", "d", "e", "f"]
    model = CheckableListModel(
        view=list_view,
        proxy=QSortFilterProxyModel(),
    )
    model.load_items(items)
    model.load_checked_items(items[1:4])

    assert model.rowCount(QModelIndex()) > 0
    qtmodeltester.check(model)


def test_contents() -> None:
    """Items are sorted. A click changes the checked items and is announced once."""

    def click(row: int, state: Qt.CheckState) -> tuple[str, ...]:
        index = model.index(row)
        model.setData(index, state.value, Qt.ItemDataRole.CheckStateRole)
        return model.checked_items

    model = CheckableListModel(Mock(), Mock())
    model.load_items(["b", "c", "a"])
    model.load_checked_items(["c"])
    observer = Mock()
    model.event_checked_items_changed.append(observer)
    changed_rows: list[int] = []
    model.dataChanged.connect(lambda index, _: changed_rows.append(index.row()))

    checked, unchecked = Qt.CheckState.Checked, Qt.CheckState.Unchecked
    states = [[unchecked], [unchecked], [checked]]
    assert get_rows(model) == [["a"], ["b"], ["c"]]
    assert get_rows(model, Qt.ItemDataRole.CheckStateRole) == states

    assert click(0, checked) == ("c", "a")
    assert click(0, checked) == ("c", "a")
    assert observer.call_count == 1
    assert click(2, unchecked) == ("a",)
    assert observer.call_count == 2
    assert changed_rows == [0, 2]
