from datetime import date
from decimal import Decimal
from unittest.mock import Mock

import pytest
from PyQt6.QtCore import QModelIndex, QSortFilterProxyModel
from PyQt6.QtWidgets import QTableView, QWidget
from src.view_models.value_table_model import ValueTableModel, ValueType
from tests.view_models.get_rows import SORT_ROLE, get_headers, get_rows
lazy from pytestqt.modeltest import ModelTester
lazy from pytestqt.qtbot import QtBot


def test_value_table_model(qtbot: QtBot, qtmodeltester: ModelTester) -> None:
    parent = QWidget()
    qtbot.add_widget(parent)
    list_view = QTableView(parent)
    model = ValueTableModel(
        view=list_view, proxy=QSortFilterProxyModel(), type_=ValueType.EXCHANGE_RATE
    )
    data = [(date(2022, 1, 1), Decimal("1.0")), (date(2022, 1, 2), Decimal("2.0"))]
    model.load_data(data)

    assert model.rowCount(QModelIndex()) > 0
    qtmodeltester.check(model)


@pytest.mark.parametrize(
    ("type_", "header"),
    [
        (ValueType.EXCHANGE_RATE, "Quote"),
        (ValueType.SECURITY_PRICE, "Price (EUR)"),
        (ValueType.NET_WORTH, "Net Worth (EUR)"),
    ],
)
def test_contents(type_: ValueType, header: str) -> None:
    """Values are rounded only if the number of decimals is given."""

    model = ValueTableModel(Mock(), Mock(), type_, "EUR")
    data = [(date(2022, 1, 2), Decimal("1234.567")), (date(2022, 1, 1), Decimal(2))]
    model.load_data(data)
    assert get_headers(model) == ["Date", header]
    assert get_rows(model) == [["02.01.2022", "1,234.567"], ["01.01.2022", "2"]]
    assert get_rows(model, SORT_ROLE) == [
        [date(2022, 1, 2).toordinal(), 1234.567],
        [date(2022, 1, 1).toordinal(), 2.0],
    ]
    model.load_data(data, decimals=2)
    assert get_rows(model) == [["02.01.2022", "1,234.57"], ["01.01.2022", "2.00"]]
