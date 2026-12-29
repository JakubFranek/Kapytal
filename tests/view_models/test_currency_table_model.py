from unittest.mock import Mock

from PyQt6.QtCore import QModelIndex, QSortFilterProxyModel, Qt
from PyQt6.QtWidgets import QTableView, QWidget
from src.view_models.currency_table_model import CurrencyTableModel
from src.views import icons
from tests.models.test_record_keeper import (
    get_preloaded_record_keeper_with_various_transactions,
)
from tests.view_models.get_rows import get_headers, get_rows
lazy from pytestqt.modeltest import ModelTester
lazy from pytestqt.qtbot import QtBot
lazy from src.models.record_keeper import RecordKeeper


def test_currency_table_model(qtbot: QtBot, qtmodeltester: ModelTester) -> None:
    parent = QWidget()
    qtbot.add_widget(parent)
    tree_view = QTableView(parent)
    record_keeper = get_preloaded_record_keeper_with_various_transactions()
    proxy = QSortFilterProxyModel(tree_view)
    model = CurrencyTableModel(
        view=tree_view,
        proxy=proxy,
    )
    model.load_data(record_keeper.currencies, record_keeper.base_currency)

    assert model.rowCount(QModelIndex()) > 0
    qtmodeltester.check(model)


def test_contents(record_keeper: RecordKeeper) -> None:
    """Only the base currency has an icon."""

    record_keeper.add_currency("JPY", 0)
    model = CurrencyTableModel(Mock(), Mock())
    model.load_data(record_keeper.currencies, record_keeper.base_currency)
    assert get_headers(model) == ["Code", "Decimals"]
    assert get_rows(model) == [["CZK", "2"], ["EUR", "2"], ["JPY", "0"]]
    assert get_rows(model, Qt.ItemDataRole.DecorationRole) == [
        [icons.base_currency, None],
        [None, None],
        [None, None],
    ]
