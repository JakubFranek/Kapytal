from unittest.mock import Mock

from PyQt6.QtCore import QModelIndex, QSortFilterProxyModel
from PyQt6.QtWidgets import QWidget
from src.models.statistics.attribute_stats import calculate_attribute_stats
from src.view_models.attribute_table_model import AttributeTableModel
from src.views.forms.payee_form import PayeeForm
from src.views.forms.tag_form import TagForm
from tests.models.test_record_keeper import (
    get_preloaded_record_keeper_with_various_transactions,
)
from tests.view_models.get_rows import SORT_ROLE, get_headers, get_rows
lazy from pytestqt.modeltest import ModelTester
lazy from pytestqt.qtbot import QtBot
lazy from src.models.record_keeper import RecordKeeper


def test_payee_table_model(qtbot: QtBot, qtmodeltester: ModelTester) -> None:
    parent = QWidget()
    qtbot.add_widget(parent)
    payee_form = PayeeForm(parent)
    record_keeper = get_preloaded_record_keeper_with_various_transactions()

    relevant_transactions = (
        record_keeper.cash_transactions + record_keeper.refund_transactions
    )
    payee_stats = calculate_attribute_stats(
        relevant_transactions,
        record_keeper.base_currency,
        record_keeper.payees,
    ).values()

    model = AttributeTableModel(
        view=payee_form.tableView,
        proxy=QSortFilterProxyModel(),
    )
    model.load_attribute_stats(payee_stats)

    assert model.rowCount(QModelIndex()) > 0
    qtmodeltester.check(model)


def test_tag_table_model(qtbot: QtBot, qtmodeltester: ModelTester) -> None:
    parent = QWidget()
    qtbot.add_widget(parent)
    tag_form = TagForm(parent)
    record_keeper = get_preloaded_record_keeper_with_various_transactions()
    relevant_transactions = (
        record_keeper.cash_transactions + record_keeper.refund_transactions
    )
    tag_stats = calculate_attribute_stats(
        relevant_transactions,
        record_keeper.base_currency,
        record_keeper.tags,
    ).values()

    proxy = QSortFilterProxyModel(parent)
    model = AttributeTableModel(
        view=tag_form.tableView,
        proxy=proxy,
    )
    model.load_attribute_stats(tag_stats)
    proxy.setSourceModel(model)
    tag_form.tableView.setModel(proxy)

    assert model.rowCount(QModelIndex()) > 0
    qtmodeltester.check(model)


def test_contents(record_keeper: RecordKeeper) -> None:
    """Balances are in the base currency. Refunds are included."""

    model = AttributeTableModel(Mock(), Mock())
    payee_stats = calculate_attribute_stats(
        record_keeper.transactions, record_keeper.base_currency, record_keeper.payees
    )
    model.load_attribute_stats(payee_stats.values())
    assert get_headers(model) == ["Name", "Transactions", "Balance"]
    assert get_rows(model) == [
        ["Employer", 1, "10,000.00 CZK"],
        ["Shop", 2, "-400.00 CZK"],
        ["Bistro", 1, "-260.00 CZK"],
    ]
    assert get_rows(model, SORT_ROLE) == [
        ["Employer", 1, 10000.0],
        ["Shop", 2, -400.0],
        ["Bistro", 1, -260.0],
    ]

    tag_stats = calculate_attribute_stats(
        record_keeper.transactions, record_keeper.base_currency, record_keeper.tags
    )
    model.load_attribute_stats(tag_stats.values())
    assert get_rows(model) == [
        ["Shared", 2, "-200.00 CZK"],
        ["Trip", 0, "0.00 CZK"],
    ]
