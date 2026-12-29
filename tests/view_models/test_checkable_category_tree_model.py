import pytest
from PyQt6.QtCore import QModelIndex, Qt
from PyQt6.QtWidgets import QTreeView, QWidget
from src.view_models.checkable_category_tree_model import (
    CategorySelectionMode,
    CheckableCategoryTreeModel,
)
from tests.models.test_record_keeper import (
    get_preloaded_record_keeper_with_various_transactions,
)
from tests.view_models.get_rows import get_rows
lazy from pytestqt.modeltest import ModelTester
lazy from pytestqt.qtbot import QtBot
lazy from src.models.record_keeper import RecordKeeper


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

    assert model.rowCount(QModelIndex()) > 0
    qtmodeltester.check(model)


@pytest.mark.parametrize(
    ("mode", "food_unchecked", "restaurants_checked"),
    [
        (
            CategorySelectionMode.HIERARCHICAL,
            ["Salary"],
            ["Food/Restaurants", "Salary"],
        ),
        (
            CategorySelectionMode.INDIVIDUAL,
            ["Food/Groceries", "Food/Restaurants", "Salary"],
            ["Food/Groceries", "Food/Restaurants", "Salary"],
        ),
    ],
)
def test_contents(
    mode: CategorySelectionMode,
    food_unchecked: list[str],
    restaurants_checked: list[str],
    record_keeper: RecordKeeper,
) -> None:
    """In the hierarchical mode, a click on a category also changes its children."""

    def click(index: QModelIndex, state: Qt.CheckState) -> list[str]:
        model.setData(index, state.value, Qt.ItemDataRole.CheckStateRole)
        return sorted(category.path for category in model.checked_categories)

    model = CheckableCategoryTreeModel()
    model.load_flat_categories(record_keeper.categories)
    model.set_selection_mode(mode)
    assert get_rows(model) == [["Food"], ["Groceries"], ["Restaurants"], ["Salary"]]

    food = model.index(0, 0, QModelIndex())
    restaurants = model.index(1, 0, food)
    assert click(food, Qt.CheckState.Unchecked) == food_unchecked
    assert click(restaurants, Qt.CheckState.Checked) == restaurants_checked
