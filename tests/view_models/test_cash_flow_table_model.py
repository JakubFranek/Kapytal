from datetime import date
from unittest.mock import Mock

from PyQt6.QtCore import Qt
from src.models.statistics.cashflow_stats import (
    PeriodType,
    calculate_periodic_cash_flow,
)
from src.view_models.cash_flow_table_model import CashFlowTableModel
from tests.view_models.get_rows import SORT_ROLE, get_headers, get_rows
lazy from pytestqt.modeltest import ModelTester
lazy from src.models.record_keeper import RecordKeeper


def test_contents(record_keeper: RecordKeeper, qtmodeltester: ModelTester) -> None:
    """The rows are months, their average and total. Transfers between the given
    accounts are not a cash flow. In February, a share grows from 10 EUR to 11 EUR
    when 2 are sold and there is a dividend of 4 EUR. In March, 8 shares grow from
    10 EUR to 12 EUR, and 1 EUR grows from 25 CZK to 26 CZK."""

    model = CashFlowTableModel(Mock(), Mock())
    model.load_cash_flow_stats(
        calculate_periodic_cash_flow(
            record_keeper.transactions,
            record_keeper.accounts,
            record_keeper.get_currency("CZK"),
            PeriodType.MONTH,
            date(2024, 1, 1),
            date(2024, 3, 31),
        )
    )
    periods = ["Jan 2024", "Feb 2024", "Mar 2024", "Average", "Total"]
    assert get_headers(model, Qt.Orientation.Vertical) == periods
    columns = zip(*get_rows(model), strict=True)
    assert dict(zip(get_headers(model), map(list, columns), strict=True)) == {
        "Income": ["10,000.00", "0.00", "0.00", "3,333.33", "10,000.00"],
        "Inward Transfers": ["0.00"] * 5,
        "Refunds": ["100.00", "0.00", "0.00", "33.33", "100.00"],
        "Initial Balances": ["3,500.00", "0.00", "0.00", "1,166.67", "3,500.00"],
        "Total Inflow": ["13,600.00", "0.00", "0.00", "4,533.33", "13,600.00"],
        "Expenses": ["-500.00", "0.00", "-260.00", "-253.33", "-760.00"],
        "Outward Transfers": ["0.00"] * 5,
        "Total Outflow": ["-500.00", "0.00", "-260.00", "-253.33", "-760.00"],
        "Cash Flow": ["13,100.00", "0.00", "-260.00", "4,280.00", "12,840.00"],
        "Securities Gain / Loss": ["0.00", "150.00", "496.00", "215.33", "646.00"],
        "Currencies Gain / Loss": ["0.00", "0.00", "126.00", "42.00", "126.00"],
        "Total Gain / Loss": ["0.00", "150.00", "622.00", "257.33", "772.00"],
        "Net Growth": ["13,100.00", "150.00", "362.00", "4,537.33", "13,612.00"],
        "Savings Rate": ["97.04 %", "nan %", "nan %", "97.04 %", "nan %"],
    }
    assert get_rows(model, SORT_ROLE)[3] == [
        *(3333.33, 0.0, 33.33, 1166.67, 4533.33, -253.33, 0.0, -253.33, 4280.0),
        *(215.33, 42.0, 257.33, 4537.33, 131 / 135),
    ]
    qtmodeltester.check(model)
