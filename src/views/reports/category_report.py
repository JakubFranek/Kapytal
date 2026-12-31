from enum import Enum, auto
lazy from collections.abc import Collection, Mapping, Sequence

from PyQt6.QtCore import QSignalBlocker, Qt, pyqtSignal
from PyQt6.QtGui import QContextMenuEvent, QCursor
from PyQt6.QtWidgets import (
    QHeaderView,
    QLineEdit,
    QMenu,
    QWidget,
)
from src.utilities.not_none import not_none
from src.views import colors, icons
from src.views.base_classes.custom_widget import CustomWidget
from src.views.dialogs.busy_dialog import busy_indicator
from src.views.ui_files.reports.Ui_category_report import Ui_CategoryReport
from src.views.widgets.charts.stacked_bar_chart_view import (
    StackedBarChartView,
    create_data_series,
)
from src.views.widgets.charts.sunburst_chart_view import (
    SunburstChartView,
    SunburstNode,
)
lazy from src.models.model_objects.currency_objects import Currency
lazy from src.models.statistics.category_stats import CategoryStats
lazy from src.views.widgets.charts.stacked_bar_chart_view import DataSeries


class StatsType(Enum):
    INCOME = auto()
    EXPENSE = auto()


class CategoryReport(CustomWidget, Ui_CategoryReport):
    signal_show_transactions = pyqtSignal()
    signal_recalculate_report = pyqtSignal()
    signal_selection_changed = pyqtSignal()
    signal_sunburst_slice_clicked = pyqtSignal(str)
    signal_bar_clicked = pyqtSignal(str, str)
    signal_search_text_changed = pyqtSignal(str)

    def __init__(
        self,
        title: str,
        currency_code: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent=parent)
        self.setupUi(self)

        self.setWindowFlag(Qt.WindowType.Window)
        self.setWindowTitle(title)
        self.setWindowIcon(icons.category)
        self.currencyNoteLabel.setText(f"All values in {currency_code}")

        background = colors.get_tab_widget_background()

        self.sunburst_chart_view = SunburstChartView(
            self, clickable_slices=True, background_color=background
        )
        not_none(self.sunburstChartTab.layout()).addWidget(self.sunburst_chart_view)

        self.bar_chart_view = StackedBarChartView(self, background_color=background)
        not_none(self.barChartTab.layout()).addWidget(self.bar_chart_view)

        self.actionExpand_All.setIcon(icons.expand)
        self.actionCollapse_All.setIcon(icons.collapse)
        self.actionShow_Hide_Period_Columns.setIcon(icons.calendar)
        self.actionShow_Transactions.setIcon(icons.table)
        self.actionRecalculate_Report.setIcon(icons.refresh)

        self.actionExpand_All.triggered.connect(self.treeView.expandAll)
        self.actionCollapse_All.triggered.connect(self.treeView.collapseAll)
        self.actionShow_Hide_Period_Columns.triggered.connect(self._show_hide_periods)
        self.actionShow_Transactions.triggered.connect(
            self.signal_show_transactions.emit
        )
        self.actionRecalculate_Report.triggered.connect(self.signal_recalculate_report)

        self.actionShow_Hide_Period_Columns.setCheckable(True)
        self.actionShow_Hide_Period_Columns.setChecked(True)
        self.actionRecalculate_Report.setEnabled(False)

        self.expandAllToolButton.setDefaultAction(self.actionExpand_All)
        self.collapseAllToolButton.setDefaultAction(self.actionCollapse_All)
        self.hidePeriodsToolButton.setDefaultAction(self.actionShow_Hide_Period_Columns)
        self.recalculateReportToolButton.setDefaultAction(self.actionRecalculate_Report)
        self.showTransactionsToolButton.setDefaultAction(self.actionShow_Transactions)

        self.sunburstTypeComboBox.addItem("Income")
        self.sunburstTypeComboBox.addItem("Expense")
        self.sunburstTypeComboBox.setCurrentText("Income")
        self.sunburstTypeComboBox.currentTextChanged.connect(
            self._sunburst_combobox_text_changed
        )

        self.barTypeComboBox.addItem("Income")
        self.barTypeComboBox.addItem("Expense")
        self.barTypeComboBox.setCurrentText("Income")
        self.barTypeComboBox.currentTextChanged.connect(self._bar_combobox_text_changed)

        self.periodComboBox.currentTextChanged.connect(
            self._sunburst_combobox_text_changed
        )

        self.treeView.contextMenuEvent = self._create_context_menu
        self.treeView.doubleClicked.connect(self._tree_view_double_clicked)

        self.sunburst_chart_view.signal_slice_clicked.connect(
            self.signal_sunburst_slice_clicked
        )
        self.bar_chart_view.signal_bar_clicked.connect(self.signal_bar_clicked)

        self.searchLineEdit.textChanged.connect(self.signal_search_text_changed)
        self.searchLineEdit.addAction(
            icons.magnifier, QLineEdit.ActionPosition.LeadingPosition
        )

    @property
    def sunburst_stats_type(self) -> StatsType:
        if self.sunburstTypeComboBox.currentText() == "Income":
            return StatsType.INCOME
        return StatsType.EXPENSE

    @property
    def bar_stats_type(self) -> StatsType:
        if self.barTypeComboBox.currentText() == "Income":
            return StatsType.INCOME
        return StatsType.EXPENSE

    @property
    def sunburst_period(self) -> str:
        return self.periodComboBox.currentText()

    def finalize_setup(self) -> None:
        for column in range(not_none(self.treeView.model()).columnCount()):
            not_none(self.treeView.header()).setSectionResizeMode(
                column, QHeaderView.ResizeMode.ResizeToContents
            )
        not_none(self.treeView.selectionModel()).selectionChanged.connect(
            self.signal_selection_changed
        )

    def show_form(self) -> None:
        super().show_form()
        width = self.splitter.size().width()
        self.splitter.setSizes([width // 2, width // 2])

    def load_stats(
        self,
        income_periodic_stats: Mapping[str, Sequence[CategoryStats]],
        expense_periodic_stats: Mapping[str, Sequence[CategoryStats]],
        base_currency: Currency,
    ) -> None:
        self._income_periodic_stats = income_periodic_stats
        self._expense_periodic_stats = expense_periodic_stats
        self._base_currency = base_currency

        periods = tuple(income_periodic_stats.keys())
        self._setup_sunburst_combobox(periods)
        # Updates bar chart without user needing to update combobox manually
        self._bar_combobox_text_changed()

    def set_recalculate_report_action_state(self, *, enabled: bool) -> None:
        self.actionRecalculate_Report.setEnabled(enabled)
        if enabled:
            self.recalculateReportToolButton.setToolButtonStyle(
                Qt.ToolButtonStyle.ToolButtonTextBesideIcon
            )
        else:
            self.recalculateReportToolButton.setToolButtonStyle(
                Qt.ToolButtonStyle.ToolButtonIconOnly
            )

    def set_show_transactions_action_state(self, *, enable: bool) -> None:
        self.actionShow_Transactions.setEnabled(enable)

    def _setup_sunburst_combobox(self, periods: Collection[str]) -> None:
        with QSignalBlocker(self.periodComboBox):
            for period in periods:
                self.periodComboBox.addItem(period)
        self.periodComboBox.setCurrentText(periods[-1])

    def _sunburst_combobox_text_changed(self) -> None:
        type_ = self.sunburstTypeComboBox.currentText()
        data = (
            self._income_periodic_stats
            if type_ == "Income"
            else self._expense_periodic_stats
        )
        selected_period = self.periodComboBox.currentText()
        sunburst_data = _convert_category_stats_to_sunburst_data(
            data[selected_period], self._base_currency
        )
        self.sunburst_chart_view.load_data(sunburst_data)

    def _bar_combobox_text_changed(self) -> None:
        type_ = self.barTypeComboBox.currentText()
        data = (
            self._income_periodic_stats
            if type_ == "Income"
            else self._expense_periodic_stats
        )
        bar_data = _convert_category_stats_to_bar_data(data)
        period_names = (key for key in data if key not in {"Total", "Average"})
        self.bar_chart_view.load_data(bar_data, period_names=period_names)

    def _show_hide_periods(self) -> None:
        state = self.actionShow_Hide_Period_Columns.isChecked()
        message = "Showing " if state else "Hiding "
        with busy_indicator(self, message + "columns, please wait..."):
            if state:
                for column in range(
                    1, not_none(self.treeView.model()).columnCount() - 2
                ):
                    self.treeView.showColumn(column)
            else:
                for column in range(
                    1, not_none(self.treeView.model()).columnCount() - 2
                ):
                    self.treeView.hideColumn(column)

    def _create_context_menu(self, event: QContextMenuEvent | None) -> None:
        self.menu = QMenu(self)
        self.menu.addAction(self.actionShow_Transactions)
        self.menu.popup(QCursor.pos())

    def _tree_view_double_clicked(self) -> None:
        if self.actionShow_Transactions.isEnabled():
            self.signal_show_transactions.emit()


def _convert_category_stats_to_sunburst_data(
    stats: Sequence[CategoryStats], currency: Currency
) -> tuple[SunburstNode]:
    balance = 0.0
    level = 1

    children: list[SunburstNode] = []
    root_node = SunburstNode(
        "Total", "Total", 0, currency.code, currency.decimals, [], None
    )
    for item in stats:
        if item.category.parent is not None:
            continue
        node = _create_node(item, stats, level + 1, root_node)
        balance += node.value
        children.append(node)
    children.sort(key=lambda x: abs(x.value), reverse=True)
    root_node.children = children
    root_node.value = balance
    return (root_node,)


def _convert_category_stats_to_bar_data(
    stats: Mapping[str, Sequence[CategoryStats]],
) -> tuple[DataSeries, ...]:
    if not stats["Total"]:
        return ()
    periods = [
        {
            item.category.name: item.known_balance
            for item in items
            if item.category.parent is None
        }
        for period, items in stats.items()
        if period not in {"Total", "Average"}
    ]
    return create_data_series(periods, stats["Total"][0].known_balance.currency)


def _create_node(
    stats: CategoryStats,
    all_stats: Collection[CategoryStats],
    level: int,
    parent: SunburstNode,
) -> SunburstNode:
    node = SunburstNode(
        stats.category.name,
        stats.category.path,
        0.0
        if stats.known_balance.is_nan()
        else abs(float(stats.known_balance.value_rounded)),
        parent.unit,
        parent.decimals,
        [],
        parent,
    )

    for item in all_stats:
        if item.category in stats.category.children:
            child_node = _create_node(item, all_stats, level + 1, node)
            node.children.append(child_node)
    child_value_sum = sum(child.value for child in node.children)

    # this is needed because CategoryStats can report a different number than
    # the sum of children (due to refunds), as children are pre-separated by whether
    # they are positive or negative but CategoryStats sum all balances together
    node.value = max(node.value, child_value_sum)
    node.children.sort(key=lambda x: abs(x.value), reverse=True)
    return node
