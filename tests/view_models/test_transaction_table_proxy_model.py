from unittest.mock import Mock

from PyQt6.QtCore import QModelIndex
from PyQt6.QtWidgets import QWidget
from src.models.model_objects.cash_objects import CashTransfer
from src.models.model_objects.security_objects import SecurityTransfer
from src.models.transaction_filters.base_transaction_filter import FilterMode
from src.models.transaction_filters.transaction_filter import TransactionFilter
from src.view_models.proxy_models.transaction_table_proxy_model import (
    TransactionTableProxyModel,
)
from src.view_models.transaction_table_model import TransactionTableModel
from src.views.constants import TransactionTableColumn
from src.views.widgets.transaction_table_widget import TransactionTableWidget
from tests.view_models.get_rows import get_rows
lazy from pytestqt.modeltest import ModelTester
lazy from pytestqt.qtbot import QtBot
lazy from src.models.record_keeper import RecordKeeper


def test_transaction_table_proxy_model(
    qtbot: QtBot, qtmodeltester: ModelTester, record_keeper: RecordKeeper
) -> None:
    parent = QWidget()
    qtbot.add_widget(parent)
    view = TransactionTableWidget(parent)

    source = TransactionTableModel(Mock(), Mock(), Mock())
    source.load_data(record_keeper.transactions, {}, record_keeper.base_currency)
    filter_ = TransactionFilter()
    model = TransactionTableProxyModel(parent=view, transaction_filter=filter_)
    model.setSourceModel(source)

    assert model.rowCount(QModelIndex()) > 0
    qtmodeltester.check(model)


def test_filter(record_keeper: RecordKeeper) -> None:
    """Only rows which pass the filter are shown. A new filter is used at once."""

    def get_descriptions() -> list[str]:
        return [row[TransactionTableColumn.DESCRIPTION] for row in get_rows(proxy)]

    source = TransactionTableModel(Mock(), Mock(), Mock())
    source.load_data(record_keeper.transactions, {}, record_keeper.base_currency)
    proxy = TransactionTableProxyModel(source, TransactionFilter())
    proxy.setSourceModel(source)
    assert get_descriptions() == [t.description for t in record_keeper.transactions]

    transaction_filter = TransactionFilter()
    transaction_filter.set_type_filter(
        [CashTransfer, SecurityTransfer], FilterMode.KEEP
    )
    proxy.transaction_filter = transaction_filter
    assert get_descriptions() == ["Exchange", "Move"]
