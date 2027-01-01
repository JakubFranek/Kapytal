import logging
import re
lazy from collections.abc import Collection
lazy from uuid import UUID

from PyQt6.QtCore import QSortFilterProxyModel, Qt
from PyQt6.QtWidgets import QApplication
from src.models.base_classes.account import Account
from src.models.custom_exceptions import InvalidOperationError
from src.models.model_objects.cash_objects import (
    CashAccount,
    CashTransaction,
    CashTransactionType,
    CashTransfer,
    CategorizedCashTransaction,
    RefundTransaction,
)
from src.models.model_objects.currency_objects import ConversionFactorNotFoundError
from src.models.model_objects.security_objects import (
    SecurityTransaction,
    SecurityTransactionType,
    SecurityTransfer,
)
from src.models.transaction_filters.transaction_filter import TransactionFilter
from src.models.user_settings import user_settings
from src.presenters.dialog.cash_transaction_dialog_presenter import (
    CashTransactionDialogPresenter,
)
from src.presenters.dialog.cash_transfer_dialog_presenter import (
    CashTransferDialogPresenter,
)
from src.presenters.dialog.import_transactions_presenter import (
    ImportTransactionsDialogPresenter,
)
from src.presenters.dialog.refund_transaction_dialog_presenter import (
    RefundTransactionDialogPresenter,
)
from src.presenters.dialog.security_transaction_dialog_presenter import (
    SecurityTransactionDialogPresenter,
)
from src.presenters.dialog.security_transfer_dialog_presenter import (
    SecurityTransferDialogPresenter,
)
from src.presenters.dialog.transaction_tags_dialog_presenter import (
    TransactionTagsDialogPresenter,
)
from src.presenters.form.transaction_filter.transaction_filter_form_presenter import (
    TransactionFilterFormPresenter,
)
from src.presenters.form.transaction_table_form_presenter import (
    TransactionTableFormPresenter,
)
from src.presenters.utilities.are_all_instances import are_all_instances
from src.presenters.utilities.event import Event
from src.presenters.utilities.handle_exception import handle_exception
from src.utilities.not_none import not_none
from src.view_models.proxy_models.transaction_table_proxy_model import (
    TransactionTableProxyModel,
)
from src.view_models.transaction_table_model import SEARCH_ROLE, TransactionTableModel
from src.views.constants import TransactionTableColumn
from src.views.dialogs.busy_dialog import busy_indicator
from src.views.utilities.handle_exception import display_error_message
from src.views.utilities.message_box_functions import ask_yes_no_question
lazy from src.models.base_classes.transaction import Transaction
lazy from src.models.model_objects.account_group import AccountGroup
lazy from src.models.record_keeper import RecordKeeper
lazy from src.presenters.dialog.transaction_dialog_presenter import (
    TransactionDialogPresenter,
)
lazy from src.views.widgets.transaction_table_widget import TransactionTableWidget

COLUMNS_SECURITY_RELATED = {
    TransactionTableColumn.SECURITY,
    TransactionTableColumn.SHARES,
    TransactionTableColumn.AMOUNT_PER_SHARE,
}
COLUMNS_CASH_TRANSFERS = {
    TransactionTableColumn.AMOUNT_RECEIVED,
    TransactionTableColumn.AMOUNT_SENT,
}
COLUMNS_HIDDEN_BY_DEFAULT = {
    TransactionTableColumn.UUID,
    TransactionTableColumn.DATETIME_CREATED,
}


class TransactionsPresenter:
    event_data_changed = Event()
    event_account_tree_check_all_items = Event()

    def __init__(
        self, view: TransactionTableWidget, record_keeper: RecordKeeper
    ) -> None:
        self._view = view
        self._record_keeper = record_keeper
        self._account_tree_shown_accounts = frozenset(record_keeper.accounts)

        self._initialize_model()
        self._initialize_presenters()
        self._initialize_view()
        self._connect_to_signals()
        self._connect_events()
        self._update_model_data()
        self._load_column_order()
        self._view.finalize_setup()

    @property
    def transaction_filter_form_presenter(self) -> TransactionFilterFormPresenter:
        return self._transaction_filter_form_presenter

    @property
    def transaction_table_form_presenter(self) -> TransactionTableFormPresenter:
        return self._transaction_table_form_presenter

    @property
    def checked_accounts(self) -> frozenset[Account]:
        return self._transaction_filter_form_presenter.checked_accounts

    @property
    def checked_account_items(self) -> frozenset[Account | AccountGroup]:
        return self._transaction_filter_form_presenter.checked_account_items

    def load_account_tree_checked_items(
        self, account_items: Collection[Account | AccountGroup]
    ) -> None:
        """Called when an account is checked or unchecked, and after each change of
        data."""

        accounts = frozenset(
            account for account in account_items if isinstance(account, Account)
        )
        self._account_tree_shown_accounts = accounts
        self._model.valid_accounts = accounts
        self._transaction_filter_form_presenter.update_account_tree_checked_items(
            account_items
        )
        self._model.sort_again_if_needed()
        self._transaction_table_form_presenter.sort_again_if_needed()

    def get_visible_transactions(self) -> tuple[Transaction, ...]:
        return self._model.get_visible_items()

    def load_record_keeper(self, record_keeper: RecordKeeper) -> None:
        self._record_keeper = record_keeper
        self._cash_transaction_dialog_presenter.load_record_keeper(record_keeper)
        self._cash_transfer_dialog_presenter.load_record_keeper(record_keeper)
        self._security_transaction_dialog_presenter.load_record_keeper(record_keeper)
        self._security_transfer_dialog_presenter.load_record_keeper(record_keeper)
        self._refund_transaction_dialog_presenter.load_record_keeper(record_keeper)
        self._transaction_tags_dialog_presenter.load_record_keeper(record_keeper)
        self._import_transactions_dialog_presenter.load_record_keeper(record_keeper)
        self._transaction_filter_form_presenter.load_record_keeper(record_keeper)
        self._transaction_table_form_presenter.load_record_keeper(record_keeper)
        self._account_tree_shown_accounts = frozenset(record_keeper.accounts)
        self._apply_filter()  # reset by loading, so do it before filtering the new data
        self._reset_model()
        self._update_number_of_shown_transactions()
        self._selection_changed()
        self._update_table_columns()
        self._view.resize_table_to_contents()

    def update_base_currency(self) -> None:
        self._model.base_currency = self._record_keeper.base_currency

    def update_filter_models(self) -> None:
        self._transaction_filter_form_presenter.update_models()

    def refresh_view(self) -> None:
        not_none(self._view.tableView.viewport()).update()

    def resize_table_to_contents(self) -> None:
        self._view.resize_table_to_contents()

    def reapply_sort(self) -> None:
        self._proxy_regex_sort_filter.setDynamicSortFilter(True)

    def set_widget_visibility(self, *, visible: bool) -> None:
        if visible and self._view.isHidden():
            logging.debug("Showing TransactionTableWidget")
            self._view.show()
        elif not visible and not self._view.isHidden():
            logging.debug("Hiding TransactionTableWidget")
            self._view.hide()

    def import_transactions(self) -> None:
        self._import_transactions_dialog_presenter.run_dialog()

    def _reset_model(self) -> None:
        """Resets the TransactionTableModel only."""
        self._model.pre_reset_model()
        self._update_model_data()
        self._model.post_reset_model()

    def _update_model_data(self) -> None:
        self._model.load_data(
            self._record_keeper.transactions,
            self._record_keeper.transaction_uuid_dict,
            self._record_keeper.base_currency,
        )

    def _update_table_columns(self) -> None:
        if not self._view.auto_column_visibility:
            return

        visible_transactions = self._model.get_visible_items()

        any_security_related = False
        any_cash_transfers = False
        any_with_categories = False
        any_non_base_amount = False
        for transaction in visible_transactions:
            if not any_security_related and isinstance(
                transaction, (SecurityTransaction, SecurityTransfer)
            ):
                any_security_related = True
            if not any_cash_transfers and isinstance(transaction, CashTransfer):
                any_cash_transfers = True
            if not any_with_categories and isinstance(
                transaction, CategorizedCashTransaction
            ):
                any_with_categories = True
            if (
                not any_non_base_amount
                and isinstance(
                    transaction,
                    CategorizedCashTransaction | SecurityTransaction,
                )
                and transaction.currency != self._record_keeper.base_currency
            ):
                any_non_base_amount = True
            if (
                any_security_related
                and any_cash_transfers
                and any_with_categories
                and any_non_base_amount
            ):
                break

        shown_accounts = tuple(self._account_tree_shown_accounts)
        single_cash_account = len(shown_accounts) == 1 and isinstance(
            shown_accounts[0], CashAccount
        )

        for column in TransactionTableColumn:
            if column not in COLUMNS_HIDDEN_BY_DEFAULT:
                self._view.set_column_visibility(column, show=True)
            if column in COLUMNS_SECURITY_RELATED:
                self._view.set_column_visibility(column, show=any_security_related)
            if column in COLUMNS_CASH_TRANSFERS:
                self._view.set_column_visibility(column, show=any_cash_transfers)
            if column == TransactionTableColumn.CATEGORY:
                self._view.set_column_visibility(column, show=any_with_categories)
            if column == TransactionTableColumn.BALANCE:
                self._view.set_column_visibility(column, show=single_cash_account)
            if column == TransactionTableColumn.AMOUNT_NATIVE:
                self._view.set_column_visibility(column, show=any_non_base_amount)

    def _search_filter(self, pattern: str) -> None:
        if self._validate_regex(pattern) is False:
            return
        self._model.columns_not_searched = self._get_columns_not_searched()
        self._proxy_regex_sort_filter.setFilterRegularExpression(pattern)
        self._update_number_of_shown_transactions()
        self._update_table_columns()
        self.resize_table_to_contents()

    def _get_columns_not_searched(self) -> set[TransactionTableColumn]:
        # In the automatic mode, other columns are hidden only because none of
        # the shown transactions uses them, which can change with the search
        columns = (
            COLUMNS_HIDDEN_BY_DEFAULT
            if self._view.auto_column_visibility
            else TransactionTableColumn
        )
        table = self._view.tableView
        return {column for column in columns if table.isColumnHidden(column)}

    def _validate_regex(self, pattern: str) -> bool:
        try:
            re.compile(pattern)
        except re.error:
            return False
        else:
            return True

    def _initialize_model(self) -> None:
        self._proxy_transaction_filter = TransactionTableProxyModel(
            self._view, TransactionFilter()
        )
        self._proxy_regex_sort_filter = QSortFilterProxyModel(self._view)

        self._model = TransactionTableModel(
            self._view.tableView,
            self._proxy_regex_sort_filter,
            self._proxy_transaction_filter,
        )
        self._proxy_transaction_filter.setSourceModel(self._model)

        self._proxy_regex_sort_filter.setSourceModel(self._proxy_transaction_filter)
        self._proxy_regex_sort_filter.setFilterCaseSensitivity(
            Qt.CaseSensitivity.CaseInsensitive
        )
        self._proxy_regex_sort_filter.setFilterKeyColumn(-1)
        self._proxy_regex_sort_filter.setFilterRole(SEARCH_ROLE)
        self._proxy_regex_sort_filter.setSortRole(Qt.ItemDataRole.UserRole)
        self._proxy_regex_sort_filter.setSortCaseSensitivity(
            Qt.CaseSensitivity.CaseInsensitive
        )
        self._proxy_regex_sort_filter.sort(0, Qt.SortOrder.DescendingOrder)

        self._view.tableView.setModel(self._proxy_regex_sort_filter)

    def _initialize_presenters(self) -> None:
        self._cash_transaction_dialog_presenter = CashTransactionDialogPresenter(
            self._view, self._record_keeper
        )
        self._cash_transfer_dialog_presenter = CashTransferDialogPresenter(
            self._view, self._record_keeper
        )
        self._security_transaction_dialog_presenter = (
            SecurityTransactionDialogPresenter(self._view, self._record_keeper)
        )
        self._security_transfer_dialog_presenter = SecurityTransferDialogPresenter(
            self._view, self._record_keeper
        )
        self._refund_transaction_dialog_presenter = RefundTransactionDialogPresenter(
            self._view, self._record_keeper
        )
        self._transaction_tags_dialog_presenter = TransactionTagsDialogPresenter(
            self._view, self._record_keeper
        )
        self._import_transactions_dialog_presenter = ImportTransactionsDialogPresenter(
            self._view, self._record_keeper
        )
        self._transaction_filter_form_presenter = TransactionFilterFormPresenter(
            self._view, self._record_keeper, self._account_tree_shown_accounts
        )
        self._transaction_table_form_presenter = TransactionTableFormPresenter(
            self._record_keeper
        )

        self._transaction_dialog_presenters: tuple[TransactionDialogPresenter, ...] = (
            self._cash_transaction_dialog_presenter,
            self._cash_transfer_dialog_presenter,
            self._security_transaction_dialog_presenter,
            self._security_transfer_dialog_presenter,
            self._refund_transaction_dialog_presenter,
            self._import_transactions_dialog_presenter,
        )

    def _initialize_view(self) -> None:
        self._view.resize_table_to_contents()
        self._view.set_column_visibility(TransactionTableColumn.UUID, show=False)
        self._view.set_column_visibility(
            TransactionTableColumn.DATETIME_CREATED, show=False
        )

    def _connect_to_signals(self) -> None:
        self._view.signal_search_text_changed.connect(self._search_filter)

        self._view.signal_income.connect(
            lambda: self._cash_transaction_dialog_presenter.run_add_dialog(
                CashTransactionType.INCOME, self._account_tree_shown_accounts
            )
        )
        self._view.signal_expense.connect(
            lambda: self._cash_transaction_dialog_presenter.run_add_dialog(
                CashTransactionType.EXPENSE, self._account_tree_shown_accounts
            )
        )
        self._view.signal_cash_transfer.connect(
            lambda: self._cash_transfer_dialog_presenter.run_add_dialog(
                self._account_tree_shown_accounts
            )
        )
        self._view.signal_buy.connect(
            lambda: self._security_transaction_dialog_presenter.run_add_dialog(
                SecurityTransactionType.BUY
            )
        )
        self._view.signal_dividend.connect(
            lambda: self._security_transaction_dialog_presenter.run_add_dialog(
                SecurityTransactionType.DIVIDEND
            )
        )
        self._view.signal_sell.connect(
            lambda: self._security_transaction_dialog_presenter.run_add_dialog(
                SecurityTransactionType.SELL
            )
        )
        self._view.signal_security_transfer.connect(
            lambda: self._security_transfer_dialog_presenter.run_add_dialog(
                self._account_tree_shown_accounts
            )
        )

        self._view.signal_delete.connect(self._delete_transactions)
        self._view.signal_duplicate.connect(self._duplicate_transaction)
        self._view.signal_edit.connect(self._edit_transactions)
        self._view.signal_copy_uuids.connect(self._copy_uuids)

        self._view.signal_filter_transactions.connect(
            self._show_filter_transactions_form
        )

        self._view.signal_add_tags.connect(self._add_tags)
        self._view.signal_remove_tags.connect(self._remove_tags)

        self._view.signal_selection_changed.connect(self._selection_changed)
        self._view.signal_refund.connect(self._refund_transaction)
        self._view.signal_find_related.connect(self._find_related)
        self._view.signal_reset_columns.connect(self._reset_columns)
        self._view.signal_save_column_order.connect(self._save_column_order)
        self._view.signal_load_column_order.connect(self._load_column_order)

    def _connect_events(self) -> None:
        for presenter in self._transaction_dialog_presenters:
            presenter.event_update_model.append(self._update_model_data)
            presenter.event_data_changed.append(self._data_changed)
            presenter.event_pre_add.append(self._model.pre_add)
            presenter.event_post_add.append(self._model.post_add)

        self._transaction_tags_dialog_presenter.event_data_changed.append(
            self._data_changed
        )

        self._refund_transaction_dialog_presenter.event_update_model.append(
            self._update_model_data
        )
        self._refund_transaction_dialog_presenter.event_data_changed.append(
            self._data_changed
        )

        self._transaction_filter_form_presenter.event_filter_changed.append(
            self._filter_changed
        )
        self._transaction_filter_form_presenter.event_account_tree_check_all_items.append(
            self.event_account_tree_check_all_items
        )

        self._transaction_table_form_presenter.event_data_changed.append(
            self._data_changed
        )

    def _delete_transactions(self) -> None:
        transactions = self._model.get_selected_items()
        no_of_transactions = len(transactions)
        if no_of_transactions == 0:
            raise ValueError("Cannot delete unselected Transaction.")

        logging.debug(
            f"Asking user to confirm deletion of {no_of_transactions} Transaction(s)"
        )
        if not ask_yes_no_question(
            self._view,
            f"Are you sure you want to delete {no_of_transactions} Transaction(s)?",
            "Remove Transactions?",
        ):
            logging.debug("User cancelled Transaction(s) deletion")
            return

        # refunds must be removed before the refunded transactions
        transactions = sorted(
            transactions, key=lambda t: not isinstance(t, RefundTransaction)
        )
        any_deleted = False
        n_refunded = 0
        for transaction in transactions:
            try:
                self._record_keeper.remove_transactions((transaction.uuid,))
                logging.info(
                    f"Removed {transaction.__class__.__name__}: "
                    f"uuid={transaction.uuid!s}"
                )
                self._model.pre_remove_item(transaction)
                self._update_model_data()
                self._model.post_remove_item()
                any_deleted = True
            except InvalidOperationError:
                n_refunded += 1
            except Exception as exception:
                handle_exception(exception)
        if any_deleted:
            self._update_number_of_shown_transactions()
            self._update_table_columns()
            self.event_data_changed()
        if n_refunded:
            display_error_message(
                f"{n_refunded} Transaction(s) cannot be deleted, because they are "
                "refunded. Delete the Refunds first.",
                title="Warning",
            )

    def _duplicate_transaction(self) -> None:
        transactions = self._model.get_selected_items()
        if len(transactions) != 1:
            raise InvalidOperationError("Only a single Transaction can be duplicated.")

        transaction = transactions[0]
        if isinstance(transaction, CashTransaction):
            self._cash_transaction_dialog_presenter.run_duplicate_dialog(transaction)
        if isinstance(transaction, CashTransfer):
            self._cash_transfer_dialog_presenter.run_duplicate_dialog(transaction)
        if isinstance(transaction, SecurityTransaction):
            self._security_transaction_dialog_presenter.run_duplicate_dialog(
                transaction
            )
        if isinstance(transaction, SecurityTransfer):
            self._security_transfer_dialog_presenter.run_duplicate_dialog(transaction)
        if isinstance(transaction, RefundTransaction):
            raise InvalidOperationError("Cannot duplicate RefundTransaction.")

    def _edit_transactions(self) -> None:
        transactions = self._model.get_selected_items()
        if len(transactions) == 0:
            raise InvalidOperationError("Cannot edit zero Transactions.")

        if are_all_instances(transactions, CashTransaction):
            self._cash_transaction_dialog_presenter.run_edit_dialog(transactions)
            return
        if are_all_instances(transactions, CashTransfer):
            self._cash_transfer_dialog_presenter.run_edit_dialog(transactions)
            return
        if are_all_instances(transactions, RefundTransaction):
            self._refund_transaction_dialog_presenter.run_edit_dialog(transactions)
            return
        if are_all_instances(transactions, SecurityTransaction):
            self._security_transaction_dialog_presenter.run_edit_dialog(transactions)
            return
        if are_all_instances(transactions, SecurityTransfer):
            self._security_transfer_dialog_presenter.run_edit_dialog(transactions)
            return

        display_error_message(
            "All edited Transactions must be of the same type.", title="Warning"
        )

    def _refund_transaction(self) -> None:
        selected_transactions = self._model.get_selected_items()
        if not are_all_instances(selected_transactions, CashTransaction):
            raise InvalidOperationError("Only Cash Transactions can be refunded.")
        self._refund_transaction_dialog_presenter.run_add_dialog(selected_transactions)

    def _add_tags(self) -> None:
        transactions = self._model.get_selected_items()
        if len(transactions) == 0:
            raise InvalidOperationError("Cannot add Tags to zero Transactions.")

        if any(
            isinstance(transaction, RefundTransaction) for transaction in transactions
        ):
            display_error_message("Cannot add Tags to a Refund.", title="Warning")
            return

        self._transaction_tags_dialog_presenter.run_add_dialog(transactions)

    def _remove_tags(self) -> None:
        transactions = self._model.get_selected_items()
        if len(transactions) == 0:
            raise InvalidOperationError("Cannot remove Tags from zero Transactions.")

        if any(
            isinstance(transaction, RefundTransaction) for transaction in transactions
        ):
            display_error_message("Cannot remove Tags from a Refund.", title="Warning")
            return

        self._transaction_tags_dialog_presenter.run_remove_dialog(transactions)

    def _selection_changed(self) -> None:
        transactions = self._model.get_selected_items()

        enable_refund = False
        enable_find_related = False
        enable_duplicate = True
        if len(transactions) == 1:
            transaction = transactions[0]
            if (
                isinstance(transaction, CashTransaction)
                and transaction.type_ == CashTransactionType.EXPENSE
            ):
                enable_refund = True
                enable_find_related = transaction.is_refunded
            if isinstance(transaction, RefundTransaction):
                enable_duplicate = False
                enable_find_related = True

        self._view.set_actions(
            n_selected=len(transactions),
            enable_refund=enable_refund,
            enable_find_related=enable_find_related,
            enable_duplicate=enable_duplicate,
        )

        self._update_selected_transactions_amount(transactions)

    def _find_related(self) -> None:
        transactions = self._model.get_selected_items()
        if len(transactions) > 1:
            raise ValueError(
                "Cannot find related Transactions for more than one Transaction."
            )

        transaction = transactions[0]
        if not isinstance(transaction, CashTransaction) and not isinstance(
            transaction, RefundTransaction
        ):
            raise TypeError(
                "Cannot find related Transactions for a Transaction which is not a "
                "CashTransaction nor a RefundTransaction."
            )

        logging.info(
            f"User requested to find Transactions related to: {transaction.uuid}"
        )
        if isinstance(transaction, RefundTransaction):
            refunded_transaction = transaction.refunded_transaction
        else:
            refunded_transaction = transaction

        refunds = refunded_transaction.refunds
        uuids = [refund.uuid for refund in refunds] + [refunded_transaction.uuid]
        self._transaction_filter_form_presenter.show_only_uuids(uuids)

    def _show_filter_transactions_form(self) -> None:
        self._transaction_filter_form_presenter.show_form()

    def _filter_changed(self) -> None:
        with busy_indicator(self._view, "Filtering Transactions, please wait..."):
            QApplication.processEvents()  # two calls show the dialog reliably

            self._apply_filter()
            self._update_number_of_shown_transactions()
            self._update_table_columns()
            self.resize_table_to_contents()

    def _apply_filter(self) -> None:
        presenter = self._transaction_filter_form_presenter
        self._proxy_transaction_filter.transaction_filter = presenter.transaction_filter
        self._view.set_filter_active(active=presenter.filter_active)
        self._view.set_filter_tooltip(presenter.active_filter_names)

    def _data_changed(self, uuids: Collection[UUID] | None = None) -> None:
        if uuids is not None:
            self._model.emit_data_changed_for_uuids(uuids)

        self._update_table_columns()
        if len(self._record_keeper.transactions) <= 1:
            self.resize_table_to_contents()
        self._update_number_of_shown_transactions()
        self._update_selected_transactions_amount(self._model.get_selected_items())
        self.event_data_changed()

    def _update_number_of_shown_transactions(self) -> None:
        n_visible = self._proxy_regex_sort_filter.rowCount()
        n_total = len(self._record_keeper.transactions)
        logging.debug(f"Visible Transactions: {n_visible}/{n_total}")
        self._view.set_shown_transactions(n_visible, n_total)

    def _update_selected_transactions_amount(
        self, transactions: Collection[Transaction]
    ) -> None:
        base_currency = self._record_keeper.base_currency
        if base_currency is None:
            self._view.set_selected_amount(len(transactions), "N/A")
            return

        amount = base_currency.zero_amount
        for transaction in transactions:
            if isinstance(transaction, CategorizedCashTransaction):
                _amount = transaction.get_amount(transaction.account)
            elif (
                isinstance(transaction, SecurityTransaction)
                and transaction.type_ == SecurityTransactionType.DIVIDEND
            ):
                _amount = transaction.amount
            else:
                continue

            try:
                amount += _amount.convert(base_currency, transaction.date_)
            except ConversionFactorNotFoundError:
                self._view.set_selected_amount(len(transactions), "N/A")
                return

        self._view.set_selected_amount(len(transactions), amount.to_str_rounded())

    def _reset_columns(self) -> None:
        for column in TransactionTableColumn:
            self._view.set_column_visibility(
                column, show=column not in COLUMNS_HIDDEN_BY_DEFAULT
            )
        self._view.auto_column_visibility = True
        self._update_table_columns()
        self._view.reset_column_order()

    def _copy_uuids(self) -> None:
        selected_transactions = self._model.get_selected_items()
        uuids = [str(transaction.uuid) for transaction in selected_transactions]
        not_none(QApplication.clipboard()).setText(",\n".join(uuids))

    def _save_column_order(self) -> None:
        order = self._view.get_column_order()
        user_settings.settings.transaction_table_column_order = order
        user_settings.save()
        self._view.column_order_saved()

    def _load_column_order(self) -> None:
        order = user_settings.settings.transaction_table_column_order
        if not order:
            return

        self._view.load_column_order(order)
