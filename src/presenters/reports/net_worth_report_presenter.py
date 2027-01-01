import logging
from datetime import datetime
from typing import Any
lazy from collections.abc import Callable, Collection, Sequence

from PyQt6.QtCore import QSortFilterProxyModel, Qt
from src.models.base_classes.account import Account
from src.models.model_objects.account_group import AccountGroup
from src.models.statistics.net_worth_stats import (
    AssetStats,
    calculate_asset_stats,
    calculate_net_worth_over_time,
)
from src.models.transaction_filters.base_transaction_filter import FilterMode
from src.models.user_settings import user_settings
from src.presenters.utilities.event import Event
from src.presenters.utilities.preparing_report import preparing_report
from src.utilities.general import flatten_tree
from src.view_models.account_tree_model import AccountTreeModel
from src.view_models.asset_type_tree_model import AssetTypeTreeModel
from src.view_models.value_table_model import ValueTableModel, ValueType
from src.views.constants import AccountTreeColumn
from src.views.reports.table_and_line_chart_report import TableAndLineChartReport
from src.views.reports.tree_and_sunburst_report import TreeAndSunburstReport
from src.views.utilities.handle_exception import display_error_message
from src.views.widgets.charts.sunburst_chart_view import SunburstNode
lazy from PyQt6.QtCore import QModelIndex
lazy from PyQt6.QtWidgets import QTreeView
lazy from src.models.model_objects.currency_objects import Currency
lazy from src.models.record_keeper import RecordKeeper
lazy from src.presenters.widget.transactions_presenter import TransactionsPresenter
lazy from src.views.main_view import MainView


class NetWorthReportPresenter:
    event_update_filter_end_datetime = Event()

    def __init__(
        self,
        main_view: MainView,
        transactions_presenter: TransactionsPresenter,
        record_keeper: RecordKeeper,
    ) -> None:
        self._main_view = main_view
        self._transactions_presenter = transactions_presenter
        self._record_keeper = record_keeper
        self._filter_end_datetime: datetime | None = None
        self._connect_to_view_signals()

    def load_record_keeper(self, record_keeper: RecordKeeper) -> None:
        self._record_keeper = record_keeper

    def set_filter_end_date(self, end_date: datetime | None) -> None:
        if not isinstance(end_date, datetime) and end_date is not None:
            raise TypeError("Parameter 'end_date' must be a datetime or a None.")
        self._filter_end_datetime = end_date

    def _connect_to_view_signals(self) -> None:
        self._main_view.signal_net_worth_accounts_report.connect(
            self._create_accounts_report_with_busy_dialog
        )
        self._main_view.signal_net_worth_asset_type_report.connect(
            self._create_asset_type_report_with_busy_dialog
        )
        self._main_view.signal_net_worth_time_report.connect(
            self._create_time_report_with_busy_dialog
        )

    def _create_accounts_report_with_busy_dialog(self) -> None:
        with preparing_report(self._main_view):
            self._create_accounts_report()

    def _create_asset_type_report_with_busy_dialog(self) -> None:
        with preparing_report(self._main_view):
            self._create_asset_type_report()

    def _create_time_report_with_busy_dialog(self) -> None:
        with preparing_report(self._main_view):
            self._create_time_report()

    def _create_accounts_report(self) -> None:
        logging.debug("Net Worth Accounts Report requested")

        account_items = self._transactions_presenter.checked_account_items
        base_currency = self._record_keeper.base_currency
        if base_currency is None:
            display_error_message(
                "Set a base Currency before running this report.",
                title="Warning",
            )
            return
        if not account_items:
            display_error_message(
                "Select at least one Account before running this report.",
                title="Warning",
            )
            return

        data = calculate_accounts_sunburst_data(account_items, base_currency)
        label_text = (
            "NOTE: Sunburst charts are not able to display negative values. "
            "Hierarchy levels containing Accounts with negative balance are not shown."
        )
        report = TreeAndSunburstReport(
            "Net Worth Report - Accounts", label_text, self._main_view
        )
        ordered_account_items = sorted(account_items, key=lambda item: item.path)
        proxy = QSortFilterProxyModel(report)
        proxy.setSortRole(Qt.ItemDataRole.UserRole)
        proxy.setSortCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        proxy.setRecursiveFilteringEnabled(True)
        proxy.setFilterRole(Qt.ItemDataRole.UserRole + 1)
        model = AccountTreeModel(report.treeView, proxy)
        model.pre_reset_model()
        model.load_data(ordered_account_items, base_currency, is_complete=False)
        model.post_reset_model()
        proxy.setSourceModel(model)
        report.treeView.setModel(proxy)
        report.treeView.hideColumn(AccountTreeColumn.SHOW)

        non_native_accounts = [
            account
            for account in self._record_keeper.cash_accounts
            if account.currency != base_currency
        ]

        def update_native_balance_column() -> None:
            _update_native_balance_column(
                report.treeView, proxy, non_native_accounts, model.get_index_from_item
            )

        report.treeView.expanded.connect(update_native_balance_column)
        report.treeView.collapsed.connect(update_native_balance_column)
        report.signal_tree_expanded_state_changed.connect(update_native_balance_column)
        report.signal_search_text_changed.connect(
            lambda pattern: _filter(report.treeView, proxy, pattern)
        )
        report.searchLineEdit.setPlaceholderText("Search Accounts")
        report.finalize_setup()
        update_native_balance_column()

        report.load_data(data)
        report.show_form()

    def _create_asset_type_report(self) -> None:
        logging.debug("Net Worth Asset Type Report requested")

        accounts = self._transactions_presenter.checked_accounts
        base_currency = self._record_keeper.base_currency
        if base_currency is None:
            display_error_message(
                "Set a base Currency before running this report.",
                title="Warning",
            )
            return
        if not accounts:
            display_error_message(
                "Select at least one Account before running this report.",
                title="Warning",
            )
            return

        root_stats = calculate_asset_stats(accounts, base_currency)
        data = calculate_asset_type_sunburst_data(root_stats)
        label_text = (
            "NOTE: Sunburst charts are not able to display negative values. "
            "Hierarchy levels containing assets with negative balance are not shown."
        )
        report = TreeAndSunburstReport(
            "Net Worth Report - Asset Types", label_text, self._main_view
        )
        proxy = QSortFilterProxyModel(report)
        proxy.setSortRole(Qt.ItemDataRole.UserRole)
        proxy.setSortCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        proxy.setRecursiveFilteringEnabled(True)
        proxy.setFilterRole(Qt.ItemDataRole.UserRole + 1)
        model = AssetTypeTreeModel(report.treeView, proxy)
        model.pre_reset_model()
        model.load_data(root_stats)
        model.post_reset_model()
        proxy.setSourceModel(model)
        report.treeView.setModel(proxy)

        non_native_assets = [
            asset_stats
            for asset_stats in flatten_tree(root_stats)
            if asset_stats.amount_native is not None
        ]

        def update_native_balance_column() -> None:
            _update_native_balance_column(
                report.treeView, proxy, non_native_assets, model.get_index_from_item
            )

        report.treeView.expanded.connect(update_native_balance_column)
        report.treeView.collapsed.connect(update_native_balance_column)
        report.signal_tree_expanded_state_changed.connect(update_native_balance_column)
        report.signal_search_text_changed.connect(
            lambda pattern: _filter(report.treeView, proxy, pattern)
        )
        report.searchLineEdit.setPlaceholderText("Search Assets")
        report.finalize_setup()
        update_native_balance_column()

        report.load_data(data)
        report.show_form()

    def _create_time_report(self) -> None:
        logging.debug("Net Worth Time Report requested")

        account_items = self._transactions_presenter.checked_account_items
        accounts = frozenset(
            account for account in account_items if isinstance(account, Account)
        )
        transactions = self._transactions_presenter.get_visible_transactions()
        transactions = sorted(
            transactions, key=lambda transaction: transaction.chronological_key
        )
        if not transactions:
            display_error_message(
                "This report cannot be run because there are no Transactions passing "
                "Transaction filter.",
                title="Warning",
            )
            return

        filter_form_presenter = (
            self._transactions_presenter.transaction_filter_form_presenter
        )
        datetime_filter = filter_form_presenter.transaction_filter.datetime_filter
        if datetime_filter.mode == FilterMode.DISCARD:
            display_error_message(
                f"Datetime Filter mode={datetime_filter.mode.name} "
                "is not supported by this report.",
                title="Warning",
            )
            return

        # Request filter end datetime update
        self.event_update_filter_end_datetime()

        # If datetime filter is not set, today will be used as last date in chart
        if self._filter_end_datetime is None:
            end = datetime.now(tz=user_settings.settings.time_zone).date()
        else:  # Else, use the filter end datetime
            end = self._filter_end_datetime.date()

        start = transactions[0].date_

        base_currency = self._record_keeper.base_currency
        if base_currency is None:
            display_error_message(
                "Set a base Currency before running this report.",
                title="Warning",
            )
            return
        if not account_items:
            display_error_message(
                "Select at least one Account before running this report.",
                title="Warning",
            )
            return

        data = calculate_net_worth_over_time(accounts, base_currency, start, end)
        data = [(date, net_worth.value_rounded) for date, net_worth in data]

        label_text = (
            "NOTE: to change the date range, use the Date & Time Filter. "
            "Net Worth is calculated based on Account Filter settings."
        )
        report = TableAndLineChartReport(
            "Net Worth Report - Time", label_text, self._main_view
        )
        proxy = QSortFilterProxyModel(report)
        proxy.setSortRole(Qt.ItemDataRole.UserRole)
        proxy.setSortCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        model = ValueTableModel(
            report.tableView,
            proxy,
            ValueType.NET_WORTH,
            base_currency.code,
        )
        model.pre_reset_model()
        model.load_data(data)
        model.post_reset_model()
        proxy.setSourceModel(model)
        report.tableView.setModel(proxy)
        report.finalize_setup()

        x = []
        y = []
        for date, net_worth in data:
            x.append(date)
            y.append(net_worth)

        report.load_data(
            x,
            y,
            y_label=f"Net Worth [{base_currency.code}]",
            y_unit=base_currency.code,
            y_decimals=base_currency.decimals,
        )
        report.show_form()


def _update_native_balance_column(
    tree_view: QTreeView,
    proxy: QSortFilterProxyModel,
    non_native_items: Collection[Account | AssetStats],
    get_index: Callable[[Any], QModelIndex],
) -> None:
    """Hides the column unless any item with a value in it is visible."""

    is_shown = any(
        _is_tree_item_visible(tree_view, proxy, item, get_index)
        for item in non_native_items
    )
    tree_view.setColumnHidden(AccountTreeColumn.BALANCE_NATIVE, not is_shown)


def _is_tree_item_visible(
    tree_view: QTreeView,
    proxy: QSortFilterProxyModel,
    item: Account | AccountGroup | AssetStats,
    get_index: Callable[[Any], QModelIndex],
) -> bool:
    if item.parent is None:
        return True
    try:
        index = get_index(item.parent)
    except ValueError:
        return False  # index not found, so item is not visible by default
    if tree_view.isExpanded(proxy.mapFromSource(index)):
        return _is_tree_item_visible(tree_view, proxy, item.parent, get_index)
    return False


def _filter(tree_view: QTreeView, proxy: QSortFilterProxyModel, pattern: str) -> None:
    if ("[" in pattern and "]" not in pattern) or "[]" in pattern:
        return
    proxy.setFilterWildcard(pattern)
    tree_view.expandAll()


def calculate_accounts_sunburst_data(
    account_items: Collection[Account | AccountGroup], base_currency: Currency
) -> tuple[SunburstNode]:
    balance = 0.0
    level = 1
    nodes: list[SunburstNode] = []
    root_node = SunburstNode(
        "Total", "Total", 0, base_currency.code, base_currency.decimals, [], None
    )
    for account in account_items:
        if account.parent is not None:
            continue
        child_node = _create_account_item_node(
            account, account_items, base_currency, level + 1, root_node
        )
        if child_node.value == 0 and len(child_node.children) == 0:
            continue
        balance += child_node.value
        nodes.append(child_node)
    nodes.sort(key=lambda x: abs(x.value), reverse=True)
    root_node.children = nodes
    root_node.value = balance
    return (root_node,)


def _create_account_item_node(
    account_item: Account | AccountGroup,
    account_items: Collection[Account | AccountGroup],
    currency: Currency,
    level: int,
    parent: SunburstNode,
) -> SunburstNode:
    children: list[SunburstNode] = []
    balance = 0

    node = SunburstNode(
        account_item.name,
        account_item.path,
        0,
        currency.code,
        currency.decimals,
        [],
        parent,
    )

    if isinstance(account_item, AccountGroup):
        for _account_item in account_items:
            if _account_item in account_item.children:
                child_node = _create_account_item_node(
                    _account_item, account_items, currency, level + 1, node
                )
                if child_node.value == 0 and len(child_node.children) == 0:
                    continue
                children.append(child_node)
                balance += child_node.value
    else:
        balance = float(account_item.get_balance(currency).value_rounded)
        balance = max(0, balance)

    children.sort(key=lambda x: abs(x.value), reverse=True)
    node.children = children
    node.value = balance
    return node


def calculate_asset_type_sunburst_data(
    stats: Sequence[AssetStats],
) -> tuple[SunburstNode]:
    try:
        currency = stats[0].amount_base.currency
        currency_code = currency.code
        currency_decimals = currency.decimals
    except IndexError:
        currency_code = ""
        currency_decimals = 0

    balance = 0.0
    level = 1
    children: list[SunburstNode] = []
    root_node = SunburstNode(
        "Total", "Total", 0, currency_code, currency_decimals, [], None
    )
    for item in stats:
        child_node = _create_asset_node(item, level + 1, root_node)
        if child_node.value > 0:
            balance += child_node.value
            children.append(child_node)
    children.sort(key=lambda x: abs(x.value), reverse=True)
    root_node.children = children
    root_node.value = balance
    return (root_node,)


def _create_asset_node(
    stats: AssetStats, level: int, parent: SunburstNode
) -> SunburstNode:
    balance = 0
    node = SunburstNode(
        stats.name, stats.path, 0, parent.unit, parent.decimals, [], parent
    )
    if stats.short_name is not None:
        node.set_short_label(stats.short_name)
    children: list[SunburstNode] = []
    if stats.children:
        # unknown amounts are left out
        amounts = [
            child.amount_base.value_rounded
            for child in stats.children
            if not child.amount_base.is_nan()
        ]
        if any(amount < 0 for amount in amounts):
            balance = float(sum(amounts))
        else:
            for item in stats.children:
                child_node = _create_asset_node(item, level + 1, node)
                children.append(child_node)
                balance += child_node.value
    else:
        # also 0 if the amount is unknown (NaN), as NaN > 0 is false
        balance = max(0, float(stats.amount_base.value_rounded))
    children.sort(key=lambda x: abs(x.value), reverse=True)
    node.children = children
    node.value = balance
    return node
