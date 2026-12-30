from decimal import Decimal
from typing import Any
from unittest.mock import Mock

import pytest
from src.models.model_objects.attributes import (
    Attribute,
    AttributeType,
    Category,
    CategoryType,
)
from src.models.model_objects.currency_objects import CashAmount, Currency
from src.models.statistics.attribute_stats import AttributeStats
from src.models.statistics.category_stats import CategoryStats
from src.presenters.reports.category_report_presenter import (
    add_missing_parent_category_stats,
)
from src.views.reports.attribute_report import _convert_attribute_stats_to_bar_data
from src.views.reports.category_report import (
    _convert_category_stats_to_bar_data,
    _convert_category_stats_to_sunburst_data,
)

CZK = Currency("CZK", 2)
CAR = Category("Car", CategoryType.EXPENSE)
CAR_INSURANCE = Category("Insurance", CategoryType.EXPENSE, CAR)
INSURANCE = Category("Insurance", CategoryType.EXPENSE)


def _stats(category: Category, amount: int | str) -> CategoryStats:
    return CategoryStats(category, 0, 0, CashAmount(Decimal(amount), CZK))


def _get_values(data: Any) -> dict[str, list[int]]:
    return {
        series.name: [int(value.value_rounded) for value in series.values]
        for series in data
    }


def test_subcategory_with_name_of_category() -> None:
    """The bars show top categories, also if a subcategory has the same name."""

    stats = [_stats(CAR, -100), _stats(CAR_INSURANCE, -100), _stats(INSURANCE, -7)]
    data = _convert_category_stats_to_bar_data({"2024": stats, "Total": stats})
    assert _get_values(data) == {"Car": [100], "Insurance": [7]}


def test_empty_first_period() -> None:
    """The bars of the other periods are shown."""

    stats = [_stats(CAR, -100)]
    data = _convert_category_stats_to_bar_data(
        {"2023": [], "2024": stats, "Average": stats, "Total": stats}
    )
    assert _get_values(data) == {"Car": [0, 100]}


def test_order_of_bars() -> None:
    """The names with the highest amounts in most periods are first."""

    names = ("Shop", "Bakery", "Cinema")
    payees = {name: Attribute(name, AttributeType.PAYEE) for name in names}

    def get_stats(**amounts: int) -> list[AttributeStats]:
        return [
            AttributeStats(payees[name], 1, CashAmount(amount, CZK), set())
            for name, amount in amounts.items()
        ]

    data = _convert_attribute_stats_to_bar_data(
        {
            "2022": get_stats(Shop=-1, Bakery=-3, Cinema=-2),
            "2023": get_stats(Bakery=-5),
            "2024": get_stats(Shop=-900, Bakery=-4, Cinema=-1000),
            "Total": get_stats(Shop=-901, Bakery=-12, Cinema=-1002),
        }
    )
    values = _get_values(data)
    assert values == {"Bakery": [3, 5, 4], "Cinema": [2, 0, 1000], "Shop": [1, 0, 900]}
    assert list(values) == ["Bakery", "Cinema", "Shop"]


@pytest.mark.parametrize("periods", [(), ("2024",)])
def test_no_bars(periods: tuple[str, ...]) -> None:
    """There is nothing to show without transactions."""

    stats: dict[str, list[Any]] = {period: [] for period in (*periods, "Total")}
    assert _convert_category_stats_to_bar_data(stats) == ()
    assert _convert_attribute_stats_to_bar_data(stats) == ()


def test_unknown_amounts_are_left_out() -> None:
    """An amount without an exchange rate is not drawn, but the others are."""

    stats = [_stats(CAR, "NaN"), _stats(CAR_INSURANCE, -5), _stats(INSURANCE, -7)]
    data = _convert_category_stats_to_bar_data({"2024": stats, "Total": stats})
    assert _get_values(data) == {"Insurance": [7]}

    root = _convert_category_stats_to_sunburst_data(stats, CZK)[0]
    assert root.value == 12
    assert [(node.path, node.value) for node in root.children] == [
        ("Insurance", 7),
        ("Car", 5),
    ]


def test_missing_parents_of_category() -> None:
    """All levels above a category are added once, with the sum of their children."""

    top = Category("Top", CategoryType.EXPENSE)
    middle = Category("Middle", CategoryType.EXPENSE, top)
    first = Category("First", CategoryType.EXPENSE, middle)
    second = Category("Second", CategoryType.EXPENSE, middle)
    transactions = [Mock(categories=(category,)) for category in (first, second)]
    stats = [_stats(first, -1), _stats(second, -2)]
    for stats_, transaction in zip(stats, transactions, strict=True):
        stats_.transactions = {transaction}

    periodic_stats = {"2024": stats}
    add_missing_parent_category_stats(periodic_stats)

    added = {
        stats_.category.path: (stats_.known_balance, stats_.transactions)
        for stats_ in periodic_stats["2024"][2:]
    }
    total = (CashAmount(-3, CZK), set(transactions))
    assert added == {"Top/Middle": total, "Top": total}
    assert len(periodic_stats["2024"]) == 4
