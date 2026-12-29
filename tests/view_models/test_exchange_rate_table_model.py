from datetime import date
from decimal import Decimal
from unittest.mock import Mock

from PyQt6.QtCore import QModelIndex, QSortFilterProxyModel
from PyQt6.QtWidgets import QTableView, QWidget
from src.presenters.form.currency_form_presenter import CurrencyFormPresenter
from src.view_models.exchange_rate_table_model import (
    COLUMN_HEADERS,
    ExchangeRateTableModel,
)
from src.views.forms.currency_form import CurrencyForm
from tests.models.test_record_keeper import (
    get_preloaded_record_keeper_with_various_transactions,
)
from tests.view_models.get_rows import SORT_ROLE, get_headers, get_rows
lazy from pytestqt.modeltest import ModelTester
lazy from pytestqt.qtbot import QtBot
lazy from src.models.record_keeper import RecordKeeper


def test_exchange_rate_table_model(qtbot: QtBot, qtmodeltester: ModelTester) -> None:
    parent = QWidget()
    qtbot.add_widget(parent)
    form = CurrencyForm(parent)
    tree_view = QTableView(parent)
    record_keeper = get_preloaded_record_keeper_with_various_transactions()

    presenter = CurrencyFormPresenter(view=form, record_keeper=record_keeper)
    stats = presenter._calculate_exchange_rate_stats(record_keeper.exchange_rates)

    proxy = QSortFilterProxyModel(tree_view)
    model = ExchangeRateTableModel(view=tree_view, proxy=proxy)
    model.load_data(record_keeper.exchange_rates, stats)

    assert model.rowCount(QModelIndex()) > 0
    qtmodeltester.check(model)


def test_contents(record_keeper: RecordKeeper) -> None:
    """An unknown return is empty and it is sorted below all others."""

    record_keeper.add_currency("USD", 2)
    record_keeper.add_exchange_rate("USD", "CZK")
    periods = list(COLUMN_HEADERS.values())[3:]
    returns = {period: Decimal(i) / 4 for i, period in enumerate(periods, start=-1)}
    unknown = dict.fromkeys(periods, Decimal("NaN"))
    rates = record_keeper.exchange_rates
    model = ExchangeRateTableModel(Mock(), Mock())
    model.load_data(rates, dict(zip(rates, (returns, unknown), strict=True)))

    assert get_headers(model)[:5] == ["Code", "Latest Quote", "Latest Date", "1D", "7D"]
    known_row, unknown_row = get_rows(model)
    assert known_row[:6] == [
        "EUR/CZK",
        "26",
        "01.03.2024",
        "-0.25 %",
        "0.00 %",
        "0.25 %",
    ]
    assert known_row[-1] == "3.00 %"
    assert unknown_row == ["USD/CZK", "nan", "None"] + [None] * len(periods)

    known_row, unknown_row = get_rows(model, SORT_ROLE)
    ordinal = date(2024, 3, 1).toordinal()
    assert known_row == ["EUR/CZK", 26.0, ordinal, *map(float, returns.values())]
    assert unknown_row[2:] == [0] + [float("-inf")] * len(periods)
