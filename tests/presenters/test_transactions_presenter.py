import math
from datetime import datetime
from decimal import Decimal
from unittest.mock import Mock

import pytest
from PyQt6.QtCore import Qt
from src.models.base_classes.account import Account
from src.models.model_objects.attributes import CategoryType
from src.models.model_objects.cash_objects import CashTransactionType
from src.models.user_settings import user_settings
from src.presenters.widget import transactions_presenter
from src.presenters.widget.transactions_presenter import TransactionsPresenter
from src.utilities.not_none import not_none
from src.views.constants import TransactionTableColumn
from src.views.widgets.transaction_table_widget import TransactionTableWidget
from tests.models.test_record_keeper import (
    get_preloaded_record_keeper_with_various_transactions,
)
lazy from pytestqt.qtbot import QtBot
lazy from src.models.record_keeper import RecordKeeper

ACCOUNT = "Bank Accounts/Raiffeisen CZK"
ACCOUNT_NO_RATE = "No Rate"
ACCOUNT_EMPTY_RATE = "Empty Rate"


def _add_foreign_expense(record_keeper: RecordKeeper, code: str, path: str) -> None:
    record_keeper.add_currency(code, 2)
    record_keeper.add_cash_account(path, code, 0, "")
    record_keeper.add_cash_transaction(
        path,
        datetime.now(user_settings.settings.time_zone),
        CashTransactionType.EXPENSE,
        path,
        "Payee",
        [("Foreign", Decimal(10))],
        [],
    )


@pytest.fixture
def presenter(qtbot: QtBot) -> TransactionsPresenter:
    """Contains all types of transactions, one in a currency without an exchange rate
    and one in a currency whose exchange rate has no data."""

    record_keeper = get_preloaded_record_keeper_with_various_transactions()
    record_keeper.add_category("Foreign", CategoryType.EXPENSE)
    _add_foreign_expense(record_keeper, "XXX", ACCOUNT_NO_RATE)
    _add_foreign_expense(record_keeper, "YYY", ACCOUNT_EMPTY_RATE)
    record_keeper.add_exchange_rate("YYY", "CZK")

    view = TransactionTableWidget(None)
    qtbot.add_widget(view)
    presenter = TransactionsPresenter(view, record_keeper)
    presenter.load_record_keeper(record_keeper)
    return presenter


def _select(presenter: TransactionsPresenter, *account_paths: str) -> None:
    """Selects the first transaction of each account."""

    table = presenter._view.tableView
    selection_model = table.selectionModel()
    table_model = table.model()
    assert selection_model is not None
    assert table_model is not None
    selection_model.clearSelection()
    visible = presenter.get_visible_transactions()
    for path in account_paths:
        account = presenter._record_keeper.get_account(path, Account)
        row = next(i for i, t in enumerate(visible) if t.is_account_related(account))
        selection_model.select(
            table_model.index(row, table.columnAt(0)),
            selection_model.SelectionFlag.Select | selection_model.SelectionFlag.Rows,
        )


@pytest.mark.parametrize("n_accounts", [1, 2])
@pytest.mark.parametrize("column", TransactionTableColumn)
def test_sorting(
    presenter: TransactionsPresenter, column: TransactionTableColumn, n_accounts: int
) -> None:
    """Sorting works for every column. A NaN among the sort values would make the order
    of all rows unreliable, because it is neither smaller nor larger than any number."""

    presenter._model.valid_accounts = presenter._record_keeper.cash_accounts[
        :n_accounts
    ]
    proxy = presenter._view.tableView.model()
    assert proxy is not None

    presenter._view.tableView.sortByColumn(column, Qt.SortOrder.AscendingOrder)

    values = [
        proxy.index(row, column).data(Qt.ItemDataRole.UserRole)
        for row in range(proxy.rowCount())
    ]
    assert len(values) == len(presenter._record_keeper.transactions)
    assert not any(isinstance(v, float) and math.isnan(v) for v in values)
    if not isinstance(values[0], str):
        assert values == sorted(values)


def test_balance_is_empty_if_unknown(presenter: TransactionsPresenter) -> None:
    """There is no balance to show if several accounts are checked."""

    model = presenter._model
    model.valid_accounts = presenter._record_keeper.cash_accounts[:2]

    for row in range(model.rowCount()):
        index = model.index(row, TransactionTableColumn.BALANCE)
        assert index.data(Qt.ItemDataRole.DisplayRole) == ""
        assert index.data(Qt.ItemDataRole.ForegroundRole) is None


def test_shares_tooltip_is_empty_without_shares(
    presenter: TransactionsPresenter,
) -> None:
    """Transactions without shares do not show NaN."""

    model = presenter._model
    tooltips = [
        model.index(row, TransactionTableColumn.SHARES).data(
            Qt.ItemDataRole.ToolTipRole
        )
        for row in range(model.rowCount())
    ]
    assert "" in tooltips
    assert "NaN" not in tooltips


@pytest.mark.parametrize("hidden", [None, *TransactionTableColumn])
def test_selection_with_hidden_column(
    presenter: TransactionsPresenter, hidden: TransactionTableColumn | None
) -> None:
    """Any column can be hidden, also the first one."""

    for column in TransactionTableColumn:
        presenter._view.tableView.setColumnHidden(column, column == hidden)

    _select(presenter, ACCOUNT, ACCOUNT_NO_RATE)

    selected = presenter._model.get_selected_items()
    assert len(selected) == 2
    assert selected[1].description == ACCOUNT_NO_RATE
    assert presenter._view.actionEdit.isEnabled()
    assert not presenter._view.actionDuplicate.isEnabled()

    _select(presenter)

    assert presenter._model.get_selected_items() == ()
    assert not presenter._view.actionEdit.isEnabled()


def test_selected_total_with_missing_rate(
    presenter: TransactionsPresenter, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A total which leaves out some of the amounts would be wrong."""

    set_selected_amount = Mock()
    monkeypatch.setattr(presenter._view, "set_selected_amount", set_selected_amount)

    _select(presenter, ACCOUNT, ACCOUNT_NO_RATE)

    set_selected_amount.assert_called_with(2, "N/A")


@pytest.mark.parametrize("with_refund", [False, True])
def test_delete_refunded_transactions(
    presenter: TransactionsPresenter,
    monkeypatch: pytest.MonkeyPatch,
    *,
    with_refund: bool,
) -> None:
    """An expense can be deleted together with its refund, no matter how the table is
    sorted. All expenses which cannot be deleted are reported in one message."""

    record_keeper = presenter._record_keeper
    now = datetime.now(user_settings.settings.time_zone)
    for i in range(2):
        record_keeper.add_cash_transaction(
            f"expense {i}",
            now,
            CashTransactionType.EXPENSE,
            ACCOUNT,
            "Payee",
            [("Foreign", Decimal(10))],
            [],
        )
        expense = record_keeper.cash_transactions[-1]
        assert expense.description == f"expense {i}"
        record_keeper.add_refund(
            f"refund {i}",
            now,
            expense.uuid,
            ACCOUNT,
            "Payee",
            [("Foreign", Decimal(1))],
            [],
        )
    presenter.load_record_keeper(record_keeper)
    messages = Mock()
    monkeypatch.setattr(transactions_presenter, "handle_exception", messages)
    monkeypatch.setattr(transactions_presenter, "display_error_message", messages)
    monkeypatch.setattr(
        transactions_presenter, "ask_yes_no_question", lambda *_, **__: True
    )
    names = {"expense 0", "expense 1", "Independent"}
    record_keeper.cash_transactions[0].set_attributes(description="Independent")
    if with_refund:
        names |= {"refund 0", "refund 1"}
    n_before = len(record_keeper.transactions)

    table = presenter._view.tableView
    table.sortByColumn(TransactionTableColumn.DESCRIPTION, Qt.SortOrder.AscendingOrder)
    selection_model, table_model = table.selectionModel(), table.model()
    assert selection_model is not None
    assert table_model is not None
    for row, transaction in enumerate(presenter.get_visible_transactions()):
        if transaction.description in names:
            selection_model.select(
                table_model.index(row, 0),
                selection_model.SelectionFlag.Select
                | selection_model.SelectionFlag.Rows,
            )
    presenter._delete_transactions()

    if with_refund:
        messages.assert_not_called()
        assert len(record_keeper.transactions) == n_before - 5
    else:
        messages.assert_called_once()
        assert "2 Transaction(s)" in messages.call_args.args[0]
        assert len(record_keeper.transactions) == n_before - 1
    assert presenter._model.rowCount() == len(record_keeper.transactions)


def test_reset_columns_hides_unused_columns(presenter: TransactionsPresenter) -> None:
    """Reset Columns turns the automatic mode on, and the columns follow it at once."""

    view = presenter._view
    view.set_all_columns_visibility(show=True)
    assert not view.auto_column_visibility

    presenter._reset_columns()

    assert view.auto_column_visibility
    # several accounts are shown, so there is no common balance
    assert view.tableView.isColumnHidden(TransactionTableColumn.BALANCE)


def test_selected_amount_after_edit(
    presenter: TransactionsPresenter, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The total of the selected transactions follows an edit of one of them."""

    record_keeper = presenter._record_keeper
    record_keeper.add_cash_transaction(
        "",
        datetime.now(user_settings.settings.time_zone),
        CashTransactionType.EXPENSE,
        ACCOUNT,
        "Payee",
        [("Foreign", Decimal(10))],
        [],
    )
    presenter.load_record_keeper(record_keeper)
    amounts = Mock()
    monkeypatch.setattr(presenter._view, "set_selected_amount", amounts)
    _select(presenter, ACCOUNT)
    amounts.assert_called_with(1, "-10.00 CZK")

    (transaction,) = presenter._model.get_selected_items()
    record_keeper.edit_cash_transactions(
        [transaction.uuid], category_path_amount_pairs=[("Foreign", Decimal(7))]
    )
    presenter._data_changed([transaction.uuid])

    amounts.assert_called_with(1, "-7.00 CZK")


def test_save_column_order_is_enabled_only_after_a_change(
    presenter: TransactionsPresenter, monkeypatch: pytest.MonkeyPatch
) -> None:
    """After the saved order of columns is loaded, there is nothing to save."""

    view = presenter._view
    header = not_none(view.tableView.horizontalHeader())
    order = view.get_column_order()
    order.reverse()
    monkeypatch.setattr(
        user_settings.settings, "_transaction_table_column_order", order
    )

    presenter._load_column_order()

    assert view.get_column_order() == order
    assert not view.actionSave_Column_Order.isEnabled()
    header.moveSection(0, 1)
    assert view.actionSave_Column_Order.isEnabled()
    presenter._load_column_order()
    assert not view.actionSave_Column_Order.isEnabled()
