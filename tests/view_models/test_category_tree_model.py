from decimal import Decimal
from unittest.mock import Mock

from PyQt6.QtCore import QModelIndex
from PyQt6.QtWidgets import QWidget
from src.models.model_objects.attributes import CategoryType
from src.models.model_objects.cash_objects import CashTransactionType
from src.models.statistics.category_stats import calculate_category_stats
from src.presenters.form.category_form_presenter import CategoryFormPresenter
from src.presenters.form.transaction_table_form_presenter import (
    TransactionTableFormPresenter,
)
from src.view_models.category_tree_model import CategoryTreeModel
from src.views.forms.category_form import CategoryForm
from tests.models.test_record_keeper import (
    get_preloaded_record_keeper_with_various_transactions,
)
from tests.view_models.get_rows import SORT_ROLE, get_headers, get_rows
lazy from pytestqt.modeltest import ModelTester
lazy from pytestqt.qtbot import QtBot
lazy from src.models.record_keeper import RecordKeeper


def test_category_tree_model(qtbot: QtBot, qtmodeltester: ModelTester) -> None:
    parent = QWidget()
    qtbot.add_widget(parent)
    category_form = CategoryForm(parent)
    record_keeper = get_preloaded_record_keeper_with_various_transactions()

    transaction_table_form_presenter = TransactionTableFormPresenter(
        record_keeper=record_keeper
    )
    category_form_presenter = CategoryFormPresenter(
        view=category_form,
        record_keeper=record_keeper,
        transaction_table_form_presenter=transaction_table_form_presenter,
    )

    assert category_form_presenter._model_income.rowCount(QModelIndex()) > 0
    qtmodeltester.check(category_form_presenter._model_income)
    assert category_form_presenter._model_expense.rowCount(QModelIndex()) > 0
    qtmodeltester.check(category_form_presenter._model_expense)


def test_contents(record_keeper: RecordKeeper) -> None:
    """A parent includes its children. The number in parentheses does not. Categories
    with a zero amount in a transaction are not counted."""

    record_keeper.add_cash_transaction(
        "Snack",
        record_keeper.cash_transactions[0].datetime_,
        CashTransactionType.EXPENSE,
        "Bank/Crowns",
        "Shop",
        [("Food", Decimal(40))],
        [],
    )
    stats = calculate_category_stats(
        [*record_keeper.cash_transactions, *record_keeper.refund_transactions],
        record_keeper.base_currency,
        record_keeper.categories,
    )
    income, expense = (
        CategoryTreeModel(Mock(), Mock()),
        CategoryTreeModel(Mock(), Mock()),
    )
    income.load_data(
        [c for c in record_keeper.categories if c.type_ == CategoryType.INCOME], stats
    )
    expense.load_data(
        [c for c in record_keeper.categories if c.type_ == CategoryType.EXPENSE], stats
    )

    assert get_headers(income) == ["Name", "Transactions", "Balance"]
    assert get_rows(income) == [["Salary", 1, "10,000.00 CZK"]]
    assert get_rows(income, SORT_ROLE) == [["Salary", 1, 10000.0]]
    assert get_rows(expense) == [
        ["Food", "4 (1)", "-700.00 CZK"],
        ["Groceries", 2, "-200.00 CZK"],
        ["Restaurants", 2, "-460.00 CZK"],
    ]
    assert get_rows(expense, SORT_ROLE) == [
        ["Food", 4, -700.0],
        ["Groceries", 2, -200.0],
        ["Restaurants", 2, -460.0],
    ]
