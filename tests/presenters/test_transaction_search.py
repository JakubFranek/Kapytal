"""Search and columns of the two transaction tables."""

from datetime import UTC, datetime
from decimal import Decimal

import pytest
from PyQt6.QtWidgets import QApplication, QWidget
from src.models.model_objects.cash_objects import CashTransactionType
from src.models.model_objects.security_objects import SecurityTransactionType
from src.models.record_keeper import RecordKeeper
from src.presenters.main_presenter import MainPresenter
from src.views.constants import TransactionTableColumn
from src.views.main_view import MainView
lazy from pytestqt.qtbot import QtBot


def _create_record_keeper() -> RecordKeeper:
    """Each creation time contains 23:59, which is not in any other column."""

    record_keeper = RecordKeeper()
    record_keeper.add_currency("CZK", 2)
    record_keeper.add_currency("EUR", 2)
    record_keeper.add_exchange_rate("EUR", "CZK")
    record_keeper.add_cash_account("Cash", "CZK", 1000, "")
    record_keeper.add_cash_account("Euros", "EUR", 1000, "")
    record_keeper.add_security_account("Broker")
    record_keeper.add_security("World", "WLD", "ETF", "EUR", 0)
    for name in ("Rent", "Food"):
        record_keeper.add_cash_transaction(
            description="",
            datetime_=datetime(2026, 1, 1, tzinfo=UTC),
            transaction_type=CashTransactionType.EXPENSE,
            account_path="Cash",
            payee_name="Shop",
            category_path_amount_pairs=[(name, Decimal(1))],
            tag_name_amount_pairs=[],
        )
    record_keeper.add_security_transaction(
        "",
        datetime(2026, 1, 1, tzinfo=UTC),
        SecurityTransactionType.BUY,
        "World",
        1,
        1,
        "Broker",
        "Euros",
    )
    for transaction in record_keeper.transactions:
        transaction._datetime_created = datetime(2026, 1, 1, 23, 59, tzinfo=UTC)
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


def test_search_skips_hidden_columns(presenter: MainPresenter) -> None:
    """A row is not found by its UUID or creation time while these are hidden."""

    table = presenter._view.transaction_table_widget
    proxy = presenter._transactions_presenter._proxy_regex_sort_filter
    transaction = presenter._record_keeper.transactions[0]
    for text in (str(transaction.uuid), "59:00"):
        table.searchLineEdit.setText(text)
        assert proxy.rowCount() == 0

    # no category is visible now, so its column was hidden automatically
    assert table.tableView.isColumnHidden(TransactionTableColumn.CATEGORY)
    table.searchLineEdit.setText("food")
    assert proxy.rowCount() == 1
    assert not table.tableView.isColumnHidden(TransactionTableColumn.CATEGORY)

    table.searchLineEdit.setText("")
    assert proxy.rowCount() == 3


def test_search_in_columns_chosen_by_user(presenter: MainPresenter) -> None:
    """If the user shows or hides columns, the search follows."""

    table = presenter._view.transaction_table_widget
    proxy = presenter._transactions_presenter._proxy_regex_sort_filter
    for column, show in (
        (TransactionTableColumn.UUID, True),
        (TransactionTableColumn.CATEGORY, False),
    ):
        table.set_column_visibility(
            column, show=show, turn_off_auto_column_visibility=True
        )

    table.searchLineEdit.setText(str(presenter._record_keeper.transactions[0].uuid))
    assert proxy.rowCount() == 1
    table.searchLineEdit.setText("food")
    assert proxy.rowCount() == 0


def test_search_in_window(presenter: MainPresenter) -> None:
    """The separate window with transactions never shows these columns."""

    transactions = presenter._record_keeper.transactions
    form_presenter = presenter._transactions_presenter.transaction_table_form_presenter
    form_presenter.show_data(transactions, "", presenter._view)
    search = form_presenter._form.searchLineEdit
    for text, count in ((str(transactions[0].uuid), 0), ("59:00", 0), ("food", 1)):
        search.setText(text)
        assert form_presenter._proxy.rowCount() == count
    form_presenter._form.close()


def test_native_amount_of_security_transactions(presenter: MainPresenter) -> None:
    """The window shows the native amount if there are only foreign purchases."""

    form_presenter = presenter._transactions_presenter.transaction_table_form_presenter
    form_presenter.show_data(
        presenter._record_keeper.security_transactions, "", QWidget(presenter._view)
    )
    table = form_presenter._form.table_view
    assert not table.isColumnHidden(TransactionTableColumn.AMOUNT_NATIVE)
    form_presenter._form.close()
