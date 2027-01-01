from decimal import Decimal
from unittest.mock import Mock

import pytest
from PyQt6.QtCore import QAbstractItemModel, QModelIndex
from src.models.record_keeper import RecordKeeper
from src.view_models.account_tree_model import AccountTreeModel
from src.view_models.asset_type_tree_model import AssetTypeTreeModel
from src.view_models.category_tree_model import CategoryTreeModel
from src.view_models.checkable_account_tree_model import CheckableAccountTreeModel
from src.view_models.checkable_category_tree_model import CheckableCategoryTreeModel
from src.view_models.periodic_category_stats_tree_model import (
    PeriodicCategoryStatsTreeModel,
    RowObject,
)
from src.view_models.securities_overview_tree_model import SecuritiesOverviewTreeModel


def _get_periodic_model() -> PeriodicCategoryStatsTreeModel:
    model = PeriodicCategoryStatsTreeModel(Mock(), Mock())
    model._column_headers = ("Category", "Average", "Σ Total")
    model._root_row_objects = [RowObject("Food", "Food", [Decimal(1)], [()], None)]
    return model


tree_models = pytest.mark.parametrize(
    "model",
    [
        AccountTreeModel(Mock(), Mock()),
        AssetTypeTreeModel(Mock(), Mock()),
        CategoryTreeModel(Mock(), Mock()),
        CheckableAccountTreeModel(Mock(), Mock()),
        CheckableCategoryTreeModel(),
        SecuritiesOverviewTreeModel(Mock(), Mock()),
        _get_periodic_model(),
    ],
    ids=lambda model: type(model).__name__,
)


@tree_models
def test_index_of_missing_row_is_empty(model: QAbstractItemModel) -> None:
    """Qt expects an empty index for a row which does not exist, not an exception."""

    rows = model.rowCount(QModelIndex())
    assert not model.index(rows, 0, QModelIndex()).isValid()
    assert not model.index(-1, 0, QModelIndex()).isValid()


def test_index_of_missing_child_is_empty() -> None:
    """The same for the rows below another item."""

    record_keeper = RecordKeeper()
    record_keeper.add_account_group("Group")
    record_keeper.add_security_account("Group/Account")
    model = AccountTreeModel(Mock(), Mock())
    model.load_data(record_keeper.account_items, None)

    group = model.index(0, 0, QModelIndex())
    assert model.index(0, 0, group).isValid()
    assert not model.index(1, 0, group).isValid()
    assert not model.index(-1, 0, group).isValid()


@tree_models
def test_parent_is_optional(model: QAbstractItemModel) -> None:
    """The parent of top level items can be left out, as in other Qt models."""

    root = QModelIndex()
    assert model.rowCount() == model.rowCount(root)
    assert model.columnCount() == model.columnCount(root)
    assert model.index(0, 0) == model.index(0, 0, root)
