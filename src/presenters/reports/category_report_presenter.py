import logging
from dataclasses import dataclass
lazy from collections.abc import Callable, Collection

from PyQt6.QtCore import QSortFilterProxyModel, Qt
from src.models.custom_exceptions import InvalidOperationError
from src.models.model_objects.cash_objects import (
    CashTransaction,
    CashTransactionType,
    CategorizedCashTransaction,
)
from src.models.statistics.category_stats import (
    CategoryStats,
    calculate_periodic_category_stats,
    calculate_periodic_totals_and_averages,
)
from src.models.statistics.common_classes import TransactionBalance
from src.presenters.utilities.preparing_report import preparing_report
from src.utilities.not_none import not_none
from src.view_models.periodic_category_stats_tree_model import (
    PeriodicCategoryStatsTreeModel,
)
from src.views.reports.category_report import CategoryReport, StatsType
from src.views.utilities.handle_exception import display_error_message
from src.views.utilities.message_box_functions import ask_yes_no_question
lazy from src.models.base_classes.transaction import Transaction
lazy from src.models.model_objects.attributes import Category
lazy from src.models.model_objects.currency_objects import Currency
lazy from src.models.record_keeper import RecordKeeper
lazy from src.models.statistics.category_stats import CategoryBalance
lazy from src.presenters.widget.transactions_presenter import TransactionsPresenter
lazy from src.views.main_view import MainView

N_TRANSACTIONS_THRESHOLD = 1_000


@dataclass
class _Report:
    """One of the open reports."""

    view: CategoryReport
    model: PeriodicCategoryStatsTreeModel
    proxy: QSortFilterProxyModel
    income_stats: dict[str, list[CategoryStats]]
    expense_stats: dict[str, list[CategoryStats]]


class CategoryReportPresenter:
    def __init__(
        self,
        main_view: MainView,
        transactions_presenter: TransactionsPresenter,
        record_keeper: RecordKeeper,
    ) -> None:
        self._main_view = main_view
        self._transactions_presenter = transactions_presenter
        self._record_keeper = record_keeper
        self._connect_to_view_signals()

    def load_record_keeper(self, record_keeper: RecordKeeper) -> None:
        self._record_keeper = record_keeper

    def _connect_to_view_signals(self) -> None:
        self._main_view.signal_category_monthly_report.connect(
            lambda: self._create_periodic_report_with_busy_dialog(
                period_format="%b %Y", title="Category Report - Monthly"
            )
        )
        self._main_view.signal_category_annual_report.connect(
            lambda: self._create_periodic_report_with_busy_dialog(
                period_format="%Y", title="Category Report - Annual"
            )
        )

    def _create_periodic_report_with_busy_dialog(
        self, period_format: str, title: str
    ) -> None:
        with preparing_report(self._main_view) as self._busy_dialog:
            self._create_periodic_report(period_format, title)

    def _create_periodic_report(self, period_format: str, title: str) -> None:
        logging.debug(f"Category Report requested: {period_format=}")

        transactions = self._transactions_presenter.get_visible_transactions()
        transactions = _filter_transactions(transactions)
        n_transactions = len(transactions)
        if n_transactions == 0:
            display_error_message(
                "This report cannot be run because there are no Transactions passing "
                "Transaction filter.",
                title="Warning",
            )
            return
        if n_transactions > N_TRANSACTIONS_THRESHOLD and not ask_yes_no_question(
            self._busy_dialog,
            "The report will be generated from a large number of Transactions "
            f"({n_transactions:n}). This may take a while. "
            "Proceed anyway?",
            "Are you sure?",
        ):
            logging.debug("User cancelled the report creation")
            return

        base_currency = self._record_keeper.base_currency

        if base_currency is None:
            display_error_message(
                "Set a base Currency before running this report.",
                title="Warning",
            )
            return
        if not transactions:
            display_error_message(
                "This report cannot be run because there are no Transactions passing "
                "Transaction filter.",
                title="Warning",
            )
            return

        periodic_stats = calculate_periodic_category_stats(
            transactions,
            base_currency,
            self._record_keeper.categories,
            period_format=period_format,
        )

        (
            period_totals,
            period_income_totals,
            period_expense_totals,
            category_averages,
            category_totals,
        ) = calculate_periodic_totals_and_averages(periodic_stats, base_currency)

        view = CategoryReport(title, base_currency.code, self._main_view)
        proxy = QSortFilterProxyModel(view)
        model = PeriodicCategoryStatsTreeModel(view.treeView, proxy)
        model.load_periodic_category_stats(
            periodic_stats,
            period_totals,
            period_income_totals,
            period_expense_totals,
            category_averages,
            category_totals,
            base_currency,
        )
        proxy.setSourceModel(model)
        proxy.setSortRole(Qt.ItemDataRole.UserRole)
        proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        proxy.setRecursiveFilteringEnabled(True)
        proxy.setFilterRole(Qt.ItemDataRole.UserRole + 1)
        view.treeView.setModel(proxy)
        not_none(view.treeView.header()).setSortIndicatorClearable(True)
        view.treeView.sortByColumn(-1, Qt.SortOrder.AscendingOrder)

        income_periodic_stats: dict[str, list[CategoryStats]] = {}
        expense_periodic_stats: dict[str, list[CategoryStats]] = {}
        for period, stats in periodic_stats.items():
            income_stats, expense_stats = separate_income_and_expense_stats(
                stats, base_currency
            )
            income_periodic_stats[period] = income_stats
            expense_periodic_stats[period] = expense_stats

        income_averages, expense_averages = separate_income_and_expense_stats(
            category_averages, base_currency, divisor=len(periodic_stats)
        )
        income_periodic_stats["Average"] = income_averages
        expense_periodic_stats["Average"] = expense_averages

        income_totals, expense_totals = separate_income_and_expense_stats(
            category_totals, base_currency
        )
        income_periodic_stats["Total"] = income_totals
        expense_periodic_stats["Total"] = expense_totals

        add_missing_parent_category_stats(income_periodic_stats)
        add_missing_parent_category_stats(expense_periodic_stats)

        report = _Report(
            view, model, proxy, income_periodic_stats, expense_periodic_stats
        )
        self._connect_to_report_signals(
            report, lambda: self._recalculate_report(view, period_format, title)
        )

        view.load_stats(income_periodic_stats, expense_periodic_stats, base_currency)
        view.finalize_setup()
        self._selection_changed(report)
        view.show_form()

    def _connect_to_report_signals(
        self, report: _Report, recalculate: Callable[[], None]
    ) -> None:
        view = report.view
        view.signal_show_transactions.connect(
            lambda: self._show_selected_transactions(report)
        )
        view.signal_recalculate_report.connect(recalculate)
        view.signal_selection_changed.connect(lambda: self._selection_changed(report))
        view.signal_sunburst_slice_clicked.connect(
            lambda path: self._sunburst_slice_clicked(report, path)
        )
        view.signal_bar_clicked.connect(
            lambda period, path: self._bar_clicked(report, period, path)
        )
        view.signal_search_text_changed.connect(
            lambda pattern: self._filter(report, pattern)
        )

    def _show_selected_transactions(self, report: _Report) -> None:
        transactions, period, path = report.model.get_selected_transactions()
        title = f"Category Report - {path}, {period}"
        self._show_transaction_table(report, transactions, title)

    def _sunburst_slice_clicked(self, report: _Report, path: str) -> None:
        stats_type = report.view.sunburst_stats_type
        period = report.view.sunburst_period
        title = f"Category Report - {path}, {period}"

        data = (
            report.income_stats[period]
            if stats_type == StatsType.INCOME
            else report.expense_stats[period]
        )

        transactions: set[CategorizedCashTransaction] = set()
        if path == "Total":
            for category_stats in data:
                if category_stats.category.parent is not None:
                    continue
                transactions = transactions.union(category_stats.transactions)
        else:
            for category_stats in data:
                if category_stats.category.path == path:
                    transactions = category_stats.transactions
                    break
        if len(transactions) == 0:
            return

        self._show_transaction_table(report, transactions, title)

    def _bar_clicked(self, report: _Report, period: str, path: str) -> None:
        stats_type = report.view.bar_stats_type
        title = f"Category Report - {path}, {period}"

        data = (
            report.income_stats[period]
            if stats_type == StatsType.INCOME
            else report.expense_stats[period]
        )

        transactions: set[CategorizedCashTransaction] = set()
        for category_stats in data:
            if category_stats.category.path == path:
                transactions = category_stats.transactions
                break
        if len(transactions) == 0:
            return

        self._show_transaction_table(report, transactions, title)

    def _show_transaction_table(
        self, report: _Report, transactions: Collection[Transaction], title: str
    ) -> None:
        transaction_table_form_presenter = (
            self._transactions_presenter.transaction_table_form_presenter
        )
        transaction_table_form_presenter.event_data_changed.append(
            lambda _: report.view.set_recalculate_report_action_state(enabled=True)
        )
        transaction_table_form_presenter.show_data(transactions, title, report.view)

    def _recalculate_report(
        self, view: CategoryReport, period_format: str, title: str
    ) -> None:
        view.close()
        self._create_periodic_report_with_busy_dialog(period_format, title)

    def _selection_changed(self, report: _Report) -> None:
        try:
            report.model.update_selected_row_objects()
            transactions, _, _ = report.model.get_selected_transactions()
        except InvalidOperationError:
            enabled = False
        else:
            enabled = len(transactions) > 0
        report.view.set_show_transactions_action_state(enable=enabled)

    def _filter(self, report: _Report, pattern: str) -> None:
        if ("[" in pattern and "]" not in pattern) or "[]" in pattern:
            return

        # needed to prevent crash when filtering when any cell is selected
        not_none(report.view.treeView.selectionModel()).clearSelection()

        report.proxy.setFilterWildcard(pattern)

        # needed to prevent selecting cells when filtering unpredictably
        not_none(report.view.treeView.selectionModel()).clearSelection()

        report.view.treeView.expandAll()


def _filter_transactions(
    transactions: Collection[Transaction],
) -> tuple[CategorizedCashTransaction, ...]:
    return tuple(
        transaction
        for transaction in transactions
        if isinstance(transaction, CategorizedCashTransaction)
    )


def separate_income_and_expense_stats(
    category_stats: dict[Category, CategoryBalance] | tuple[CategoryStats, ...],
    currency: Currency,
    divisor: int = 1,
) -> tuple[list[CategoryStats], list[CategoryStats]]:
    income_stats: list[CategoryStats] = []
    expense_stats: list[CategoryStats] = []
    if isinstance(category_stats, dict):
        for category, transactions_balance in category_stats.items():
            separate_stats(
                income_stats,
                expense_stats,
                transactions_balance.transactions,
                category,
                currency,
                divisor,
            )
    elif isinstance(category_stats, tuple):
        for stats in category_stats:
            separate_stats(
                income_stats,
                expense_stats,
                stats.transactions,
                stats.category,
                currency,
                divisor,
            )
    else:
        raise TypeError("Parameter 'category_stats' must be a dict or a tuple.")

    return income_stats, expense_stats


def separate_stats(
    income_stats: list[CategoryStats],
    expense_stats: list[CategoryStats],
    transactions: Collection[CategorizedCashTransaction],
    category: Category,
    currency: Currency,
    divisor: int = 1,
) -> None:
    income_data: CategoryBalance = TransactionBalance(currency.zero_amount)
    expense_data: CategoryBalance = TransactionBalance(currency.zero_amount)
    for transaction in transactions:
        date_ = transaction.date_
        amount = transaction.get_amount_for_category(category, total=True).convert(
            currency, date_
        )
        if (
            isinstance(transaction, CashTransaction)
            and transaction.type_ == CashTransactionType.EXPENSE
        ):
            expense_data.add_transaction_balance({transaction}, amount)
        else:
            income_data.add_transaction_balance({transaction}, amount)
    if len(income_data) > 0:
        income_stats_item = CategoryStats(
            category, 0, 0, income_data.balance / divisor, income_data.transactions
        )
        income_stats_item.update_transaction_counts()
        income_stats.append(income_stats_item)
    if len(expense_data) > 0:
        expense_stats_item = CategoryStats(
            category, 0, 0, expense_data.balance / divisor, expense_data.transactions
        )
        expense_stats_item.update_transaction_counts()
        expense_stats.append(expense_stats_item)


def add_missing_parent_category_stats(
    periodic_category_stats: dict[str, list[CategoryStats]],
) -> None:
    for stats_list in periodic_category_stats.values():
        categories = {stats.category for stats in stats_list}
        missing: dict[Category, CategoryStats] = {}
        for stats in stats_list:
            parent = stats.category.parent
            while parent is not None and parent not in categories:
                if parent not in missing:
                    zero_amount = stats.known_balance.currency.zero_amount
                    missing[parent] = CategoryStats(parent, 0, 0, zero_amount)
                missing[parent].balance += stats.known_balance
                missing[parent].transactions |= stats.transactions
                parent = parent.parent
        for stats in missing.values():
            stats.update_transaction_counts()
        stats_list.extend(missing.values())
