lazy from collections.abc import Sequence

from PyQt6.QtCore import QSortFilterProxyModel, Qt, pyqtSignal
from PyQt6.QtGui import QContextMenuEvent, QCursor
from PyQt6.QtWidgets import QMenu, QWidget
from src.presenters.utilities.handle_exception import handle_exception
from src.utilities.not_none import not_none
from src.view_models.cash_flow_table_model import CashFlowTableModel
from src.views import icons
from src.views.base_classes.custom_widget import CustomWidget
from src.views.dialogs.busy_dialog import busy_indicator
from src.views.ui_files.reports.Ui_cash_flow_periodic_report import (
    Ui_CashFlowPeriodicReport,
)
from src.views.widgets.charts.cash_flow_periodic_chart_view import (
    CashFlowPeriodicChartView,
    ChartData,
)
lazy from src.models.base_classes.transaction import Transaction
lazy from src.models.statistics.cashflow_stats import CashFlowStats

STR_TO_CHART_DATA = {
    "All data": ChartData.ALL,
    "Inflows": ChartData.INFLOWS,
    "Outflows": ChartData.OUTFLOWS,
    "Cash Flow": ChartData.CASH_FLOW,
    "Total Gain / Loss": ChartData.GAIN_LOSS,
    "Net Growth": ChartData.NET_GROWTH,
    "Savings Rate": ChartData.SAVINGS_RATE,
}

MINIMUM_TABLE_HEIGHT = 600
MAXIMUM_TABLE_HEIGHT = 800


# REFACTOR: this view has a different model philosophy than the others
# (model is initialized here instead of in the presenter)
class CashFlowPeriodicReport(CustomWidget, Ui_CashFlowPeriodicReport):
    signal_show_transactions = pyqtSignal()
    signal_recalculate_report = pyqtSignal()
    signal_selection_changed = pyqtSignal()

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
        self.setWindowIcon(icons.bar_chart)

        self.currencyNoteLabel.setText(f"All values in {currency_code}")

        self.chart_widget = CashFlowPeriodicChartView(self)
        self.chartVerticalLayout.addWidget(self.chart_widget)

        self._proxy_model = QSortFilterProxyModel(self)
        self._proxy_model.setSortRole(Qt.ItemDataRole.UserRole)
        self._table_model = CashFlowTableModel(self.tableView, self._proxy_model)
        self._proxy_model.setSourceModel(self._table_model)
        self.tableView.setModel(self._proxy_model)
        not_none(self.tableView.selectionModel()).selectionChanged.connect(
            self.signal_selection_changed
        )
        not_none(self.tableView.horizontalHeader()).setSortIndicatorClearable(True)

        for key in STR_TO_CHART_DATA:
            self.dataSelectorComboBox.addItem(key)
        self.dataSelectorComboBox.setCurrentText("All data")
        self.dataSelectorComboBox.currentTextChanged.connect(
            lambda: self._combobox_text_changed(show_busy_indicator=True)
        )  # show busy indicator when combo box has been changed by user

        self.actionShow_Transactions.setIcon(icons.table)
        self.actionRecalculate_Report.setIcon(icons.refresh)
        self.actionRecalculate_Report.setEnabled(False)
        self.actionShow_Transactions.triggered.connect(
            self.signal_show_transactions.emit
        )
        self.actionRecalculate_Report.triggered.connect(self.signal_recalculate_report)

        self.recalculateReportToolButton.setDefaultAction(self.actionRecalculate_Report)
        self.showTransactionsToolButton.setDefaultAction(self.actionShow_Transactions)

        self.tableView.contextMenuEvent = self._create_context_menu
        self.tableView.doubleClicked.connect(self._table_view_double_clicked)

    def load_stats(self, stats: Sequence[CashFlowStats]) -> None:
        self._table_model.pre_reset_model()
        self._table_model.load_cash_flow_stats(stats)
        self._table_model.post_reset_model()
        self.tableView.resizeColumnsToContents()
        self.tableView.sortByColumn(-1, Qt.SortOrder.AscendingOrder)

        self._stats = stats
        # don't show busy indicator when loading report
        self._combobox_text_changed(show_busy_indicator=False)

        width, height = self._calculate_table_view_size()
        self.resize(width, height)

        self.move(
            self.parent().window().frameGeometry().topLeft()
            + self.parent().window().rect().center()
            - self.rect().center()
        )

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

    def get_selected_transactions(self) -> tuple[tuple[Transaction, ...], str, str]:
        return self._table_model.get_selected_transactions()

    def _calculate_table_view_size(self) -> tuple[int, int]:
        """Calculates a good size for the table view which
        should fit it inside the parent widget. Returns (width, height)"""

        table = self.tableView
        horizontal_header_length = not_none(table.horizontalHeader()).length()
        vertical_header_length = not_none(table.verticalHeader()).length()
        vertical_header_width = not_none(table.verticalHeader()).width()
        horizontal_header_height = not_none(table.horizontalHeader()).height()
        width = horizontal_header_length + vertical_header_width + 140
        height = vertical_header_length + horizontal_header_height + 80
        if height < MINIMUM_TABLE_HEIGHT:
            height = MINIMUM_TABLE_HEIGHT
        elif height > MAXIMUM_TABLE_HEIGHT:
            height = MAXIMUM_TABLE_HEIGHT
        return width, height

    def _combobox_text_changed(self, *, show_busy_indicator: bool) -> None:
        if not show_busy_indicator:
            chart_data = STR_TO_CHART_DATA[self.dataSelectorComboBox.currentText()]
            self.chart_widget.load_data(
                self._stats[:-1],
                chart_data,  # pass stats without Total
            )
            return

        with busy_indicator(self, "Redrawing chart, please wait..."):
            try:
                chart_data = STR_TO_CHART_DATA[self.dataSelectorComboBox.currentText()]
                self.chart_widget.load_data(
                    self._stats[:-1],
                    chart_data,  # pass stats without Total
                )
            except Exception as exception:  # noqa: BLE001 (shown to the user)
                handle_exception(exception)

    def _create_context_menu(self, _: QContextMenuEvent | None) -> None:
        self.menu = QMenu(self)
        self.menu.addAction(self.actionShow_Transactions)
        self.menu.popup(QCursor.pos())

    def _table_view_double_clicked(self) -> None:
        if self.actionShow_Transactions.isEnabled():
            self.signal_show_transactions.emit()
