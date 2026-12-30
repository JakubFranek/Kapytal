"""Sorted tables and trees stay sorted when their values change."""

from datetime import UTC, date, datetime
from decimal import Decimal
from itertools import pairwise
from typing import Any

import pytest
from PyQt6.QtCore import QModelIndex, Qt
from PyQt6.QtWidgets import QApplication, QDoubleSpinBox
from src.models.model_objects.cash_objects import (
    CashTransaction,
    CashTransactionType,
)
from src.models.model_objects.currency_objects import CashAmount
from src.models.record_keeper import RecordKeeper
from src.presenters.main_presenter import MainPresenter
from src.view_models.transaction_table_model import TransactionTableModel
from src.views.constants import (
    AccountTreeColumn,
    TransactionTableColumn,
    ValueTableColumn,
)
from src.views.dialogs.set_exchange_rate_dialog import SetExchangeRateDialog
from src.views.dialogs.set_security_price_dialog import SetSecurityPriceDialog
from src.views.main_view import MainView
lazy from pytestqt.qtbot import QtBot

ASCENDING = Qt.SortOrder.AscendingOrder
AMOUNTS = {"Rent": 50, "Food": 40, "Fuel": 30, "Fun": 20, "Pen": 10}


def _add_expense(
    record_keeper: RecordKeeper, day: int, account: str, name: str, amount: int
) -> None:
    """The name is used as the description, payee and category."""

    record_keeper.add_cash_transaction(
        description=name,
        datetime_=datetime(2026, 1, day, tzinfo=UTC),
        transaction_type=CashTransactionType.EXPENSE,
        account_path=account,
        payee_name=name,
        category_path_amount_pairs=[(name, Decimal(amount))],
        tag_name_amount_pairs=[],
    )


def _add_transfer(
    record_keeper: RecordKeeper, day: int, sender: str, recipient: str, amount: int
) -> None:
    record_keeper.add_cash_transfer(
        description="",
        datetime_=datetime(2026, 1, day, tzinfo=UTC),
        account_sender_path=sender,
        account_recipient_path=recipient,
        amount_sent=amount,
        amount_received=amount,
    )


def _create_record_keeper() -> RecordKeeper:
    record_keeper = RecordKeeper()
    record_keeper.add_currency("CZK", 2)
    record_keeper.add_currency("EUR", 2)
    record_keeper.add_exchange_rate("EUR", "CZK")
    exchange_rate = record_keeper.get_exchange_rate("EUR/CZK")
    exchange_rate.set_rates([(date(2025, 1, 1), 20), (date(2025, 1, 2), 25)])
    record_keeper.add_cash_account("Cash", "CZK", 1000, "")
    record_keeper.add_cash_account("Euros", "EUR", 45, "")
    for day, (name, amount) in enumerate(AMOUNTS.items(), start=1):
        _add_expense(record_keeper, day, "Cash", name, amount)
    _add_expense(record_keeper, 10, "Euros", "Trip", 1)

    record_keeper.add_security("World", "WLD", "ETF", "EUR", 0)
    security = record_keeper.get_security_by_name("World")
    for day, price in ((1, 10), (2, 11), (3, 12)):
        amount = CashAmount(price, security.currency)
        security.set_price(date(2026, 1, day), amount)
    return record_keeper


@pytest.fixture
def presenter(qtbot: QtBot, monkeypatch: pytest.MonkeyPatch) -> MainPresenter:
    view = MainView()
    qtbot.add_widget(view)
    monkeypatch.setattr(view, "confirm_close", lambda: True)  # closed after the test
    presenter = MainPresenter(view, QApplication.instance())
    view.show()
    presenter.show_welcome_dialog()  # closed by loading the data
    presenter._load_record_keeper(_create_record_keeper())
    return presenter


def _sort(presenter: MainPresenter, column: TransactionTableColumn) -> Any:
    table = presenter._view.transaction_table_widget.tableView
    table.sortByColumn(column, ASCENDING)
    return table


def _show_only(presenter: MainPresenter, name: str) -> None:
    """Checks only this account in the account tree."""

    tree = presenter._view.account_tree_widget.treeView
    model = tree.model()
    assert model is not None
    (index,) = model.match(model.index(0, 0), Qt.ItemDataRole.DisplayRole, name)
    tree.setCurrentIndex(index)
    presenter._account_tree_presenter._set_check_state_only()


def _get_sort_values(view: Any, column: int) -> list[Any]:
    model = view.model()
    root = QModelIndex()
    return [
        model.index(row, column, root).data(Qt.ItemDataRole.UserRole)
        for row in range(model.rowCount(root))
    ]


def _assert_sorted(view: Any, column: int) -> None:
    values = _get_sort_values(view, column)
    assert len(values) > 1
    assert all(first <= second for first, second in pairwise(values)), values


def _get_transaction(presenter: MainPresenter, name: str) -> CashTransaction:
    return next(
        transaction
        for transaction in presenter._record_keeper.cash_transactions
        if transaction.description == name
    )


def _set_amount(presenter: MainPresenter, name: str, amount: int) -> None:
    """Does what the dialog does after OK."""

    uuids = [_get_transaction(presenter, name).uuid]
    presenter._record_keeper.edit_cash_transactions(
        uuids, category_path_amount_pairs=[(name, Decimal(amount))]
    )
    presenter._transactions_presenter._data_changed(uuids)


def test_edited_amount(presenter: MainPresenter) -> None:
    """An edited transaction moves, and stays selected."""

    column = TransactionTableColumn.AMOUNT_BASE
    table = _sort(presenter, column)
    table.selectRow(0)
    model = presenter._transactions_presenter._model
    (transaction,) = model.get_selected_items()
    assert transaction.description == "Rent"

    _set_amount(presenter, "Rent", 25)

    _assert_sorted(table, column)
    assert model.get_selected_items() == (transaction,)


def test_balance_after_edit_of_other_transaction(presenter: MainPresenter) -> None:
    """An edit changes the balances of all later transactions."""

    record_keeper = presenter._record_keeper
    _add_transfer(record_keeper, 6, "Euros", "Cash", 45)
    presenter._load_record_keeper(record_keeper)
    _show_only(presenter, "Cash")
    column = TransactionTableColumn.BALANCE
    table = _sort(presenter, column)
    assert _get_sort_values(table, column) == [850, 860, 880, 895, 910, 950]

    _set_amount(presenter, "Fuel", 1)
    assert _get_sort_values(table, column) == [879, 889, 909, 910, 924, 950]


def test_balance_of_other_account(presenter: MainPresenter) -> None:
    """The balances of a transfer are different for its two accounts."""

    record_keeper = presenter._record_keeper
    _add_transfer(record_keeper, 11, "Euros", "Cash", 500)
    _add_transfer(record_keeper, 12, "Cash", "Euros", 2)
    _add_transfer(record_keeper, 13, "Cash", "Euros", 3)
    presenter._load_record_keeper(record_keeper)
    column = TransactionTableColumn.BALANCE
    table = _sort(presenter, column)
    for path in ("Cash", "Euros", "Cash"):
        _show_only(presenter, path)
        _assert_sorted(table, column)


def test_changed_exchange_rate_and_base_currency(presenter: MainPresenter) -> None:
    """Amounts in the base currency depend on both."""

    column = TransactionTableColumn.AMOUNT_BASE
    table = _sort(presenter, column)
    _assert_sorted(table, column)

    exchange_rate = presenter._record_keeper.get_exchange_rate("EUR/CZK")
    exchange_rate.set_rate(date(2026, 1, 10), 45)
    presenter._currency_form_presenter.event_data_changed()
    _assert_sorted(table, column)

    _add_expense(presenter._record_keeper, 11, "Euros", "Coffee", 2)
    exchange_rate.set_rate(date(2026, 1, 11), 1)
    presenter._load_record_keeper(presenter._record_keeper)
    table = _sort(presenter, column)
    presenter._record_keeper.set_base_currency("EUR")
    presenter._currency_form_presenter.event_base_currency_changed()
    _assert_sorted(table, column)


def test_renamed_payee(presenter: MainPresenter) -> None:
    """The names of a transaction can change without an edit of the transaction."""

    column = TransactionTableColumn.TO
    table = _sort(presenter, column)
    payee = _get_transaction(presenter, "Food").payee
    presenter._record_keeper.edit_attribute("Food", "Zoo", payee.type_)
    presenter._payee_form_presenter.event_data_changed()
    _assert_sorted(table, column)


def test_transactions_of_report(presenter: MainPresenter) -> None:
    """The window with transactions of a report or form is sorted in the same way, also
    after changes which were made elsewhere."""

    form_presenter = presenter._transactions_presenter.transaction_table_form_presenter
    transactions = presenter._record_keeper.cash_transactions
    form_presenter.show_data(transactions, "Title", presenter._view)
    column = TransactionTableColumn.AMOUNT_BASE
    table = form_presenter._form.table_view
    table.sortByColumn(column, ASCENDING)

    _set_amount(presenter, "Pen", 45)
    _assert_sorted(table, column)


def test_balance_in_account_tree(presenter: MainPresenter) -> None:
    """A transaction changes the balance of its account."""

    tree = presenter._view.account_tree_widget.treeView
    model = tree.model()
    assert model is not None
    column = AccountTreeColumn.BALANCE_BASE
    tree.sortByColumn(column, ASCENDING)
    _assert_sorted(tree, column)
    assert model.index(0, 0).data() == "Cash"

    _set_amount(presenter, "Rent", 500)
    _set_amount(presenter, "Trip", 40)
    _assert_sorted(tree, column)
    assert model.index(0, 0).data() == "Euros"


def test_edited_exchange_rate_and_price(
    presenter: MainPresenter, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The edited row moves in the history of rates and prices."""

    def set_value(dialog: Any) -> None:
        spinbox = dialog.findChild(QDoubleSpinBox)
        spinbox.setValue(100)
        dialog.signal_ok.emit()

    monkeypatch.setattr(SetExchangeRateDialog, "exec", set_value)
    monkeypatch.setattr(SetSecurityPriceDialog, "exec", set_value)

    currency_presenter = presenter._currency_form_presenter
    currency_presenter.show_form()
    security_presenter = presenter._security_form_presenter
    security_presenter.show_form()
    security_presenter.view.securityTableView.selectRow(0)
    for table, edit in (
        (
            currency_presenter.view.exchangeRateHistoryTable,
            currency_presenter._run_edit_data_point_dialog,
        ),
        (
            security_presenter.view.securityPriceTableView,
            security_presenter._run_edit_price_dialog,
        ),
    ):
        column = ValueTableColumn.VALUE
        table.sortByColumn(column, ASCENDING)
        table.selectRow(0)
        edit()
        _assert_sorted(table, column)
        assert _get_sort_values(table, column)[-1] == 100


def test_sort_values_are_calculated_once(
    presenter: MainPresenter, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sorting compares each value many times, but calculates it only once."""

    rows: list[str] = []
    original = TransactionTableModel._get_user_role_data

    def get_user_role_data(model: Any, transaction: Any, column: int) -> Any:
        rows.append(transaction.uuid)
        return original(model, transaction, column)

    monkeypatch.setattr(
        TransactionTableModel, "_get_user_role_data", get_user_role_data
    )
    _sort(presenter, TransactionTableColumn.AMOUNT_BASE)
    assert len(rows) == len(set(rows)) == len(presenter._record_keeper.transactions)
