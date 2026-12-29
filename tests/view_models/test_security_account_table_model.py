from unittest.mock import Mock

from PyQt6.QtCore import QModelIndex, QSortFilterProxyModel
from PyQt6.QtWidgets import QTableView, QWidget
from src.models.model_objects.security_objects import SecurityAccount
from src.view_models.security_account_table_model import SecurityAccountTableModel
from tests.models.test_record_keeper import (
    get_preloaded_record_keeper_with_various_transactions,
)
from tests.view_models.get_rows import SORT_ROLE, get_headers, get_rows
lazy from pytestqt.modeltest import ModelTester
lazy from pytestqt.qtbot import QtBot
lazy from src.models.record_keeper import RecordKeeper


def test_security_account_table_model(qtbot: QtBot, qtmodeltester: ModelTester) -> None:
    parent = QWidget()
    qtbot.add_widget(parent)
    view = QTableView(parent)
    record_keeper = get_preloaded_record_keeper_with_various_transactions()

    proxy = QSortFilterProxyModel(parent)
    model = SecurityAccountTableModel(
        view=view,
        proxy=proxy,
    )
    model.load_data(record_keeper.security_accounts[0], record_keeper.base_currency)
    proxy.setSourceModel(model)
    view.setModel(proxy)

    assert model.rowCount(QModelIndex()) > 0
    qtmodeltester.check(model)


def test_contents(record_keeper: RecordKeeper) -> None:
    """Shares are counted in the given account only."""

    account = record_keeper.get_account("Broker", SecurityAccount)
    model = SecurityAccountTableModel(Mock(), Mock())
    model.load_data(account, record_keeper.base_currency)
    assert dict(zip(get_headers(model), get_rows(model)[0], strict=True)) == {
        "Security": "World",
        "Symbol": "WRLD",
        "Type": "ETF",
        "Shares": "5",
        "Price": "12.00 EUR",
        "Native Total": "60.00 EUR",
        "Base Total": "1,560.00 CZK",
    }
    assert get_rows(model, SORT_ROLE) == [
        ["World", "WRLD", "ETF", 5.0, 12.0, 60.0, 1560.0]
    ]
