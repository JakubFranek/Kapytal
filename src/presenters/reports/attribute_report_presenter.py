import logging
from dataclasses import dataclass
lazy from collections.abc import Callable, Collection

from PyQt6.QtCore import QSortFilterProxyModel, Qt
from src.models.custom_exceptions import InvalidOperationError
from src.models.model_objects.attributes import AttributeType
from src.models.model_objects.cash_objects import (
    CategorizedCashTransaction,
)
from src.models.statistics.attribute_stats import (
    AttributeStats,
    calculate_periodic_attribute_stats,
    calculate_periodic_totals_and_averages,
    split_attribute_stats,
)
from src.presenters.utilities.preparing_report import preparing_report
from src.view_models.periodic_attribute_stats_table_model import (
    PeriodicAttributeStatsTableModel,
)
from src.views.reports.attribute_report import AttributeReport, StatsType
from src.views.utilities.handle_exception import display_error_message
from src.views.utilities.message_box_functions import ask_yes_no_question
lazy from src.models.base_classes.transaction import Transaction
lazy from src.models.model_objects.security_objects import SecurityTransaction
lazy from src.models.record_keeper import RecordKeeper
lazy from src.presenters.widget.transactions_presenter import TransactionsPresenter
lazy from src.views.main_view import MainView

N_TRANSACTIONS_THRESHOLD = 500


@dataclass
class _Report:
    """One of the open reports."""

    view: AttributeReport
    model: PeriodicAttributeStatsTableModel
    proxy: QSortFilterProxyModel
    attribute_type: AttributeType
    income_stats: dict[str, list[AttributeStats]]
    expense_stats: dict[str, list[AttributeStats]]


class AttributeReportPresenter:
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
        self._main_view.signal_tag_monthly_report.connect(
            lambda: self._create_periodic_report_with_busy_dialog(
                period_format="%b %Y",
                title="Tag Report - Monthly",
                attribute_type=AttributeType.TAG,
            )
        )
        self._main_view.signal_tag_annual_report.connect(
            lambda: self._create_periodic_report_with_busy_dialog(
                period_format="%Y",
                title="Tag Report - Annual",
                attribute_type=AttributeType.TAG,
            )
        )
        self._main_view.signal_payee_monthly_report.connect(
            lambda: self._create_periodic_report_with_busy_dialog(
                period_format="%b %Y",
                title="Payee Report - Monthly",
                attribute_type=AttributeType.PAYEE,
            )
        )
        self._main_view.signal_payee_annual_report.connect(
            lambda: self._create_periodic_report_with_busy_dialog(
                period_format="%Y",
                title="Payee Report - Annual",
                attribute_type=AttributeType.PAYEE,
            )
        )

    def _create_periodic_report_with_busy_dialog(
        self, period_format: str, title: str, attribute_type: AttributeType
    ) -> None:
        with preparing_report(self._main_view) as self._busy_dialog:
            self._create_periodic_report(period_format, title, attribute_type)

    def _create_periodic_report(
        self, period_format: str, title: str, attribute_type: AttributeType
    ) -> None:
        logging.debug(
            f"Attribute Report requested: {period_format=}, "
            f"attribute_type={attribute_type.name}"
        )

        transactions = self._transactions_presenter.get_visible_transactions()
        transactions = _filter_transactions(transactions)
        base_currency = self._record_keeper.base_currency
        if base_currency is None:
            display_error_message(
                "Set a base Currency before running this report.",
                title="Warning",
            )
            return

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

        attributes = (
            self._record_keeper.tags
            if attribute_type == AttributeType.TAG
            else self._record_keeper.payees
        )

        periodic_stats = calculate_periodic_attribute_stats(
            transactions,
            base_currency,
            attributes,
            period_format=period_format,
        )

        # keep only stats which are are non-zero in at least one period
        _periodic_stats: dict[str, list[AttributeStats]] = {}
        for period, stats in periodic_stats.items():
            _stats = [item for item in stats if item.known_balance.value_rounded != 0]
            _periodic_stats[period] = _stats

        (
            period_totals,
            averages,
            totals,
            income_averages,
            expense_averages,
            income_totals,
            expense_totals,
        ) = calculate_periodic_totals_and_averages(
            _periodic_stats, self._record_keeper.base_currency
        )

        view = AttributeReport(
            title, base_currency.code, attribute_type, self._main_view
        )
        view.searchLineEdit.setPlaceholderText(f"Search {attribute_type.name.title()}s")

        proxy = QSortFilterProxyModel(view)
        model = PeriodicAttributeStatsTableModel(view.tableView, proxy)
        model.load_periodic_attribute_stats(
            _periodic_stats,
            period_totals,
            averages,
            totals,
        )
        proxy.setSourceModel(model)
        proxy.setSortRole(Qt.ItemDataRole.UserRole)
        proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        proxy.setFilterRole(Qt.ItemDataRole.UserRole + 1)
        view.tableView.setModel(proxy)
        view.tableView.sortByColumn(
            model.AVERAGE_COLUMN_INDEX, Qt.SortOrder.DescendingOrder
        )

        income_periodic_stats: dict[str, list[AttributeStats]] = {}
        expense_periodic_stats: dict[str, list[AttributeStats]] = {}
        for period in periodic_stats:
            income_periodic_stats[period] = []
            expense_periodic_stats[period] = []
            for stats in periodic_stats[period]:
                income_stats, expense_stats = split_attribute_stats(
                    stats, base_currency
                )
                if income_stats.no_of_transactions > 0:
                    income_periodic_stats[period].append(income_stats)
                if expense_stats.no_of_transactions > 0:
                    expense_periodic_stats[period].append(expense_stats)

        income_periodic_stats["Average"] = []
        expense_periodic_stats["Average"] = []
        for attribute, transaction_balance in income_averages.items():
            income_periodic_stats["Average"].append(
                AttributeStats(
                    attribute,
                    len(transaction_balance),
                    transaction_balance.balance,
                    transaction_balance.transactions,
                )
            )
        for attribute, transaction_balance in expense_averages.items():
            expense_periodic_stats["Average"].append(
                AttributeStats(
                    attribute,
                    len(transaction_balance),
                    transaction_balance.balance,
                    transaction_balance.transactions,
                )
            )

        income_periodic_stats["Total"] = []
        expense_periodic_stats["Total"] = []
        for attribute, transaction_balance in income_totals.items():
            income_periodic_stats["Total"].append(
                AttributeStats(
                    attribute,
                    len(transaction_balance),
                    transaction_balance.balance,
                    transaction_balance.transactions,
                )
            )
        for attribute, transaction_balance in expense_totals.items():
            expense_periodic_stats["Total"].append(
                AttributeStats(
                    attribute,
                    len(transaction_balance),
                    transaction_balance.balance,
                    transaction_balance.transactions,
                )
            )

        report = _Report(
            view,
            model,
            proxy,
            attribute_type,
            income_periodic_stats,
            expense_periodic_stats,
        )
        self._connect_to_report_signals(
            report,
            lambda: self._recalculate_report(
                view, period_format, title, attribute_type
            ),
        )

        view.load_stats(income_periodic_stats, expense_periodic_stats)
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
        view.signal_pie_slice_clicked.connect(
            lambda name: self._pie_slice_clicked(report, name)
        )
        view.signal_bar_clicked.connect(
            lambda period, name: self._bar_clicked(report, period, name)
        )
        view.signal_search_text_changed.connect(
            lambda pattern: self._filter(report, pattern)
        )

    def _show_selected_transactions(self, report: _Report) -> None:
        transactions, period, path = report.model.get_selected_transactions()
        title = f"{report.attribute_type.name.title()} Report - {path}, {period}"
        self._show_transaction_table(report, transactions, title)

    def _pie_slice_clicked(self, report: _Report, name: str) -> None:
        stats_type = report.view.pie_stats_type
        period = report.view.pie_period
        title = f"{report.attribute_type.name.title()} Report - {name}, {period}"

        data = (
            report.income_stats[period]
            if stats_type == StatsType.INCOME
            else report.expense_stats[period]
        )

        transactions: set[CategorizedCashTransaction | SecurityTransaction] = set()
        for stats in data:
            if stats.attribute.name == name:
                transactions = stats.transactions
                break
        if len(transactions) == 0:
            return

        self._show_transaction_table(report, transactions, title)

    def _bar_clicked(self, report: _Report, period: str, name: str) -> None:
        stats_type = report.view.bar_stats_type
        title = f"{report.attribute_type.name.title()} Report - {name}, {period}"

        data = (
            report.income_stats[period]
            if stats_type == StatsType.INCOME
            else report.expense_stats[period]
        )

        transactions: set[CategorizedCashTransaction | SecurityTransaction] = set()
        for attribute_stats in data:
            if attribute_stats.attribute.name == name:
                transactions = attribute_stats.transactions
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
        self,
        view: AttributeReport,
        period_format: str,
        title: str,
        attribute_type: AttributeType,
    ) -> None:
        view.close()
        self._create_periodic_report_with_busy_dialog(
            period_format, title, attribute_type
        )

    def _selection_changed(self, report: _Report) -> None:
        try:
            transactions, _, _ = report.model.get_selected_transactions()
        except InvalidOperationError:
            enabled = False
        else:
            enabled = len(transactions) > 0
        report.view.set_show_transactions_action_state(enable=enabled)

    def _filter(self, report: _Report, pattern: str) -> None:
        if ("[" in pattern and "]" not in pattern) or "[]" in pattern:
            return
        report.proxy.setFilterWildcard(pattern)


def _filter_transactions(
    transactions: Collection[Transaction],
) -> tuple[CategorizedCashTransaction, ...]:
    return tuple(
        transaction
        for transaction in transactions
        if isinstance(transaction, CategorizedCashTransaction)
    )
