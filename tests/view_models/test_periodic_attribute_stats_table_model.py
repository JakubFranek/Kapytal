from typing import Any
from unittest.mock import Mock

from PyQt6.QtCore import Qt
from src.models.statistics.attribute_stats import (
    calculate_periodic_attribute_stats,
    calculate_periodic_totals_and_averages,
)
from src.view_models.periodic_attribute_stats_table_model import (
    PeriodicAttributeStatsTableModel,
)
from tests.view_models.get_rows import SORT_ROLE, get_headers, get_rows
lazy from pytestqt.modeltest import ModelTester
lazy from src.models.record_keeper import RecordKeeper


def test_contents(record_keeper: RecordKeeper, qtmodeltester: ModelTester) -> None:
    """The rows are payees and their total. The columns are months."""

    currency = record_keeper.get_currency("CZK")
    stats: Any = calculate_periodic_attribute_stats(
        [*record_keeper.cash_transactions, *record_keeper.refund_transactions],
        currency,
        record_keeper.payees,
    )
    totals, averages, attribute_totals, *_ = calculate_periodic_totals_and_averages(
        stats, currency
    )
    model = PeriodicAttributeStatsTableModel(Mock(), Mock())
    model.load_periodic_attribute_stats(stats, totals, averages, attribute_totals)

    months = ["January 2024", "February 2024", "March 2024"]
    assert get_headers(model) == [*months, "Average", "Σ Total"]
    payees = get_headers(model, Qt.Orientation.Vertical)
    assert dict(zip(payees, get_rows(model), strict=True)) == {
        "Bistro": ["0.00", "0.00", "-260.00", "-86.67", "Σ -260.00"],
        "Employer": ["10,000.00", "0.00", "0.00", "3,333.33", "Σ 10,000.00"],
        "Shop": ["-400.00", "0.00", "0.00", "-133.33", "Σ -400.00"],
        "Σ Total": ["Σ 9,600.00", "Σ 0.00", "Σ -260.00", "Σ 3,113.33", "Σ 9,340.00"],
    }
    assert get_rows(model, SORT_ROLE)[0] == [0.0, 0.0, -260.0, -86.67, -260.0]
    qtmodeltester.check(model)
