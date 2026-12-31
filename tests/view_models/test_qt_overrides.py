"""Qt calls the methods of the models from C++, where a wrong type of a returned
value aborts the application."""

import pytest
from PyQt6.QtCore import QSortFilterProxyModel, Qt
from PyQt6.QtWidgets import QListView, QTreeView
from src.view_models.category_tree_model import CategoryTreeModel
from src.view_models.checkable_list_model import CheckableListModel

pytestmark = pytest.mark.usefixtures("qapp")


def test_set_data_of_other_role_returns_false() -> None:
    """Qt requires a bool. It used to be None for all roles except the check state."""
    view = QListView()
    model = CheckableListModel(view, None)
    model.load_items(["a"])

    assert model.setData(model.index(0), "b", Qt.ItemDataRole.EditRole) is False


def test_tree_model_returns_its_parent_object() -> None:
    """QObject.parent() was hidden by the method which returns the parent index."""
    view = QTreeView()
    model = CategoryTreeModel(view, QSortFilterProxyModel())

    assert model.parent() is None
