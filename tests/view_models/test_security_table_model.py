from datetime import date
from decimal import Decimal
from unittest.mock import Mock

from PyQt6.QtCore import QModelIndex, QSortFilterProxyModel
from PyQt6.QtWidgets import QWidget
from src.presenters.form.security_form_presenter import SecurityFormPresenter
from src.view_models.security_table_model import COLUMN_HEADERS, SecurityTableModel
from src.views.forms.security_form import SecurityForm
from tests.models.test_record_keeper import (
    get_preloaded_record_keeper_with_various_transactions,
)
from tests.view_models.get_rows import SORT_ROLE, get_headers, get_rows
lazy from pytestqt.modeltest import ModelTester
lazy from pytestqt.qtbot import QtBot
lazy from src.models.record_keeper import RecordKeeper


def test_security_table_model(qtbot: QtBot, qtmodeltester: ModelTester) -> None:
    parent = QWidget()
    qtbot.add_widget(parent)
    security_form = SecurityForm(parent)
    record_keeper = get_preloaded_record_keeper_with_various_transactions()

    presenter = SecurityFormPresenter(view=security_form, record_keeper=record_keeper)
    returns = presenter._calculate_security_returns(record_keeper.securities)

    model = SecurityTableModel(
        view=security_form.securityTableView,
        proxy=QSortFilterProxyModel(),
    )
    model.load_securities(record_keeper.securities, returns)

    assert model.rowCount(QModelIndex()) > 0
    qtmodeltester.check(model)


def test_contents(record_keeper: RecordKeeper) -> None:
    """An unknown return is empty and it is sorted below all others."""

    record_keeper.add_security("Unknown", "", "Bond", "CZK", 0)
    periods = list(COLUMN_HEADERS.values())[5:]
    returns = {period: Decimal(i) / 4 for i, period in enumerate(periods, start=-1)}
    unknown = dict.fromkeys(periods, Decimal("NaN"))
    securities = record_keeper.securities
    model = SecurityTableModel(Mock(), Mock())
    model.load_securities(
        securities, dict(zip(securities, (returns, unknown), strict=True))
    )

    headers = ["Name", "Symbol", "Type", "Price", "Latest Date", "1D"]
    assert get_headers(model)[:6] == headers
    known_row, unknown_row = get_rows(model)
    assert known_row[:7] == [
        "World",
        "WRLD",
        "ETF",
        "12.00 EUR",
        "01.03.2024",
        "-0.25 %",
        "0.00 %",
    ]
    assert known_row[-1] == "3.00 %"
    assert unknown_row[:3] == ["Unknown", "", "Bond"]
    assert unknown_row[4:] == ["None"] + [None] * len(periods)

    known_row, unknown_row = get_rows(model, SORT_ROLE)
    ordinal = date(2024, 3, 1).toordinal()
    assert known_row[3:] == [12.0, ordinal, *map(float, returns.values())]
    assert unknown_row[5:] == [float("-inf")] * len(periods)
