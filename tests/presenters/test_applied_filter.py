"""The transaction filter which was applied decides what the app shows and reports. The
check boxes of the filter form count only after they are confirmed with OK."""

from collections import Counter
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest
from PyQt6.QtCore import QSortFilterProxyModel, Qt
from PyQt6.QtWidgets import QApplication, QDialogButtonBox
from src.models.base_classes.account import Account
from src.models.model_objects.cash_objects import CashTransactionType
from src.models.record_keeper import RecordKeeper
from src.models.transaction_filters.base_transaction_filter import FilterMode
from src.models.transaction_filters.transaction_filter import TransactionFilter
from src.presenters.main_presenter import MainPresenter
from src.presenters.reports.net_worth_report_presenter import (
    calculate_accounts_sunburst_data,
)
from src.utilities.not_none import not_none
from src.views.constants import AccountTreeColumn
from src.views.forms.transaction_filter_form import AccountFilterMode
from src.views.main_view import MainView
from src.views.reports.tree_and_sunburst_report import TreeAndSunburstReport
lazy from pytestqt.qtbot import QtBot


def _create_record_keeper() -> RecordKeeper:
    """Two accounts in a group and one outside, each with one income."""

    record_keeper = RecordKeeper()
    record_keeper.add_currency("CZK", 2)
    record_keeper.add_account_group("Bank")
    for i, path in enumerate(("Bank/A", "Bank/B", "Cash")):
        record_keeper.add_cash_account(path, "CZK", 0, "")
        record_keeper.add_cash_transaction(
            description=path,
            datetime_=datetime(2026, 1, 5, tzinfo=UTC),
            transaction_type=CashTransactionType.INCOME,
            account_path=path,
            payee_name="Work",
            category_path_amount_pairs=[("Salary", Decimal(10**i))],
            tag_name_amount_pairs=[],
        )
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


def _filter_presenter(presenter: MainPresenter) -> Any:
    return presenter._transactions_presenter._transaction_filter_form_presenter


def _show_selection(presenter: MainPresenter, *paths: str) -> Any:
    """Opens the filter form and ticks only the accounts with these paths."""

    filter_presenter = _filter_presenter(presenter)
    filter_presenter.show_form()
    filter_presenter._form.account_filter_mode = AccountFilterMode.SELECTION
    accounts = [presenter._record_keeper.get_account(path, Account) for path in paths]
    filter_presenter._account_filter_presenter._model.load_checked_accounts(accounts)
    return filter_presenter._form


def _click(form: Any, button: QDialogButtonBox.StandardButton) -> None:
    form.buttonBox.button(button).click()


def _apply_selection(presenter: MainPresenter, *paths: str) -> None:
    _click(_show_selection(presenter, *paths), QDialogButtonBox.StandardButton.Ok)


def _uncheck_in_tree(presenter: MainPresenter, name: str) -> None:
    """Unchecks an account in the account tree of the main window."""

    view = presenter._view.account_tree_widget.treeView
    view.expandAll()
    proxy = view.model()
    assert isinstance(proxy, QSortFilterProxyModel)
    (index,) = proxy.match(proxy.index(0, 0), 0, name, 1, Qt.MatchFlag.MatchRecursive)
    index = index.siblingAtColumn(1)
    proxy.setData(index, Qt.CheckState.Unchecked.value, Qt.ItemDataRole.CheckStateRole)


def _get_visible(presenter: MainPresenter) -> set[str]:
    transactions = presenter._transactions_presenter.get_visible_transactions()
    return {transaction.description for transaction in transactions}


def _get_paths(items: Any) -> set[str]:
    return {item.path for item in items}


@pytest.mark.parametrize("way", ["escape", "x", "button"])
def test_account_tree_filters_after_form_was_cancelled(
    presenter: MainPresenter, qtbot: QtBot, way: str
) -> None:
    """The account tree still filters, no matter how the filter form was closed."""

    form = _show_selection(presenter)
    if way == "escape":
        qtbot.keyClick(form, Qt.Key.Key_Escape)
    elif way == "x":
        form.close()
    else:
        _click(form, QDialogButtonBox.StandardButton.Cancel)
    assert not form.isVisible()

    _uncheck_in_tree(presenter, "Cash")

    assert _get_visible(presenter) == {"Bank/A", "Bank/B"}


def test_ticks_which_were_not_applied_are_ignored(presenter: MainPresenter) -> None:
    """Reports use the accounts of the applied filter, and the form shows them again."""

    _apply_selection(presenter, "Bank/A", "Cash")
    _show_selection(presenter, "Bank/B").close()

    transactions_presenter = presenter._transactions_presenter
    assert _get_visible(presenter) == {"Bank/A", "Cash"}
    assert _get_paths(transactions_presenter.checked_accounts) == {"Bank/A", "Cash"}

    filter_presenter = _filter_presenter(presenter)
    filter_presenter.show_form()
    account_filter_presenter = filter_presenter._account_filter_presenter
    assert filter_presenter._form.account_filter_mode == AccountFilterMode.SELECTION
    assert _get_paths(account_filter_presenter.checked_accounts) == {"Bank/A", "Cash"}


def test_ticks_are_restored_if_all_accounts_were_applied(
    presenter: MainPresenter,
) -> None:
    """A selection of all accounts turns the filter off, but is restored all the
    same."""

    _apply_selection(presenter, "Bank/A", "Bank/B", "Cash")
    _show_selection(presenter, "Bank/B").close()

    filter_presenter = _filter_presenter(presenter)
    filter_presenter.show_form()

    account_filter_presenter = filter_presenter._account_filter_presenter
    assert len(account_filter_presenter.checked_accounts) == 3


def test_partly_checked_groups_are_in_the_net_worth_chart(
    presenter: MainPresenter,
) -> None:
    """An account counts even if another account of its group is not selected."""

    _apply_selection(presenter, "Bank/A", "Cash")

    items = presenter._transactions_presenter.checked_account_items
    currency = presenter._record_keeper.base_currency
    assert currency is not None
    (total,) = calculate_accounts_sunburst_data(items, currency)
    assert _get_paths(items) == {"Bank", "Bank/A", "Cash"}
    assert total.value == 101


def _get_balances(model: Any) -> dict[str, str]:
    indexes = {
        node.path: model.createIndex(0, AccountTreeColumn.BALANCE_BASE, node)
        for node in model._node_dict.values()
    }
    return {path: index.data() for path, index in indexes.items()}


def test_partly_checked_groups_in_the_net_worth_tree(presenter: MainPresenter) -> None:
    """The tree adds up the same accounts as the chart. The main window always shows
    the balance of the whole group."""

    _apply_selection(presenter, "Bank/B", "Cash")

    presenter._view.signal_net_worth_accounts_report.emit()

    report = not_none(presenter._view.findChild(TreeAndSunburstReport))
    proxy: Any = report.treeView.model()
    balances = {"Bank": "10.00 CZK", "Bank/B": "10.00 CZK", "Cash": "100.00 CZK"}
    assert _get_balances(proxy.sourceModel()) == balances
    main_model = presenter._account_tree_presenter._model
    assert _get_balances(main_model)["Bank"] == "11.00 CZK"


def test_deleted_account_is_not_checked(presenter: MainPresenter) -> None:
    """An account which was selected in the filter and then deleted is forgotten."""

    presenter._record_keeper.add_cash_account("New", "CZK", 5, "")
    presenter._data_changed()
    _apply_selection(presenter, "New", "Cash")

    presenter._record_keeper.remove_account("New")
    presenter._data_changed()

    accounts = presenter._transactions_presenter.checked_accounts
    assert _get_paths(accounts) == {"Cash"}


def test_find_related_returns_to_the_account_tree(presenter: MainPresenter) -> None:
    """Showing single transactions replaces a selection of accounts, so the account tree
    filters again."""

    _apply_selection(presenter, "Bank/A", "Bank/B", "Cash")
    uuids = [transaction.uuid for transaction in presenter._record_keeper.transactions]
    _filter_presenter(presenter).show_only_uuids(uuids)
    _filter_presenter(presenter).show_form()
    form = _filter_presenter(presenter)._form
    _click(form, QDialogButtonBox.StandardButton.Cancel)

    _uncheck_in_tree(presenter, "Cash")

    assert _get_visible(presenter) == {"Bank/A", "Bank/B"}


def test_filter_is_reset_for_another_file(presenter: MainPresenter) -> None:
    """The filter refers to objects of the old file, so nothing of the new file would
    be shown."""

    _apply_selection(presenter, "Bank/A")
    filter_ = _filter_presenter(presenter).transaction_filter
    filter_.set_description_filter("Bank", FilterMode.KEEP, ignore_case=True)

    presenter._load_record_keeper(_create_record_keeper())

    assert _get_visible(presenter) == {"Bank/A", "Bank/B", "Cash"}
    assert not _filter_presenter(presenter).filter_active
    tooltip = presenter._view.transaction_table_widget.filterToolButton.toolTip()
    assert "Active Filters" not in tooltip
    _uncheck_in_tree(presenter, "Cash")
    assert _get_visible(presenter) == {"Bank/A", "Bank/B"}


def test_edit_keeps_the_filter(presenter: MainPresenter) -> None:
    """Changing data does not reset the filter."""

    _apply_selection(presenter, "Bank/A")

    presenter._data_changed()

    assert _get_visible(presenter) == {"Bank/A"}
    assert _filter_presenter(presenter).filter_active


def test_new_file_is_filtered_once(
    presenter: MainPresenter, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Loading a file does not filter its transactions by the accounts of the previous
    file first."""

    _uncheck_in_tree(presenter, "Cash")
    record_keeper = _create_record_keeper()
    counter: Counter = Counter()
    validate = TransactionFilter.validate_transaction

    def count(self: TransactionFilter, transaction: Any) -> bool:
        counter[transaction.uuid] += 1
        return validate(self, transaction)

    monkeypatch.setattr(TransactionFilter, "validate_transaction", count)
    presenter._load_record_keeper(record_keeper)

    assert _get_visible(presenter) == {"Bank/A", "Bank/B", "Cash"}
    for transaction in record_keeper.transactions:
        assert counter[transaction.uuid] == 1
