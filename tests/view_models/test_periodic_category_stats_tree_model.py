from datetime import datetime
from decimal import Decimal
from typing import Any
from unittest.mock import Mock

from PyQt6.QtCore import QModelIndex, Qt
from src.models.model_objects.attributes import CategoryType
from src.models.model_objects.cash_objects import CashTransactionType
from src.models.statistics.category_stats import (
    calculate_periodic_category_stats,
    calculate_periodic_totals_and_averages,
)
from src.models.user_settings import user_settings
from src.view_models.periodic_category_stats_tree_model import (
    PeriodicCategoryStatsTreeModel,
)
from tests.view_models.get_rows import SORT_ROLE, get_headers, get_rows
lazy from pytestqt.modeltest import ModelTester
lazy from src.models.record_keeper import RecordKeeper


def _get_model(record_keeper: RecordKeeper) -> PeriodicCategoryStatsTreeModel:
    currency = record_keeper.get_currency("CZK")
    stats: Any = calculate_periodic_category_stats(
        [*record_keeper.cash_transactions, *record_keeper.refund_transactions],
        currency,
        record_keeper.categories,
    )
    model = PeriodicCategoryStatsTreeModel(Mock(), Mock())
    model.load_periodic_category_stats(
        stats, *calculate_periodic_totals_and_averages(stats, currency), currency
    )
    return model


def test_contents(record_keeper: RecordKeeper, qtmodeltester: ModelTester) -> None:
    """The rows are categories, whose parents include their children, and the totals.
    The columns are months."""

    model = _get_model(record_keeper)
    months = ["January 2024", "February 2024", "March 2024"]
    assert get_headers(model) == ["Category", *months, "Average", "Σ Total"]
    rows = {row[0]: row[1:] for row in get_rows(model)}
    assert rows == {
        "Salary": ["10,000.00", "0.00", "0.00", "3,333.33", "Σ 10,000.00"],
        "Food": ["-400.00", "0.00", "-260.00", "-220.00", "Σ -660.00"],
        "Restaurants": ["-200.00", "0.00", "-260.00", "-153.33", "Σ -460.00"],
        "Groceries": ["-200.00", "0.00", "0.00", "-66.67", "Σ -200.00"],
        "Σ Income": [
            "Σ 10,000.00",
            "Σ 0.00",
            "Σ 0.00",
            "Σ 3,333.33",
            "Σ 10,000.00",
        ],
        "Σ Expense": ["Σ -400.00", "Σ 0.00", "Σ -260.00", "Σ -220.00", "Σ -660.00"],
        "Σ Total": ["Σ 9,600.00", "Σ 0.00", "Σ -260.00", "Σ 3,113.33", "Σ 9,340.00"],
    }
    food = model.index(1, 0, QModelIndex())
    assert food.data() == "Food"
    assert model.rowCount(food) == 2
    assert get_rows(model, SORT_ROLE)[1] == [
        "Food",
        -400.0,
        0.0,
        -260.0,
        -220.0,
        -660.0,
    ]
    qtmodeltester.check(model)


def test_children_which_cancel_out(record_keeper: RecordKeeper) -> None:
    """A category is shown if its children have amounts, although their sum is 0."""

    record_keeper.add_category("Hobby", CategoryType.DUAL_PURPOSE)
    record_keeper.add_category("Hobby/Sold")
    record_keeper.add_category("Hobby/Bought")
    for type_, category in (
        (CashTransactionType.INCOME, "Hobby/Sold"),
        (CashTransactionType.EXPENSE, "Hobby/Bought"),
    ):
        record_keeper.add_cash_transaction(
            category,
            datetime(2024, 1, 7, tzinfo=user_settings.settings.time_zone),
            type_,
            "Bank/Crowns",
            "Shop",
            [(category, Decimal(100))],
            [],
        )
    rows = {row[0]: row[1] for row in get_rows(_get_model(record_keeper))}
    assert rows["Hobby"] == "0.00"
    assert rows["Sold"] == "100.00"
    assert rows["Bought"] == "-100.00"


def test_children_do_not_look_like_totals(record_keeper: RecordKeeper) -> None:
    """Only the last three rows are totals, not children with the same row numbers."""

    for name in ("Drinks", "Snacks", "Spices"):
        record_keeper.add_category(f"Food/{name}")
        record_keeper.add_cash_transaction(
            f"Food/{name}",
            datetime(2024, 1, 7, tzinfo=user_settings.settings.time_zone),
            CashTransactionType.EXPENSE,
            "Bank/Crowns",
            "Shop",
            [(f"Food/{name}", Decimal(1))],
            [],
        )
    model = _get_model(record_keeper)
    food = model.index(1, 0, QModelIndex())
    assert food.data() == "Food"
    children = [model.index(row, 1, food) for row in range(model.rowCount(food))]
    assert [child.data() for child in children] == [
        "-200.00",
        "-200.00",
        *["-1.00"] * 3,
    ]
    assert {child.data(Qt.ItemDataRole.FontRole) for child in children} == {None}
