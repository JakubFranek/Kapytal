from enum import Enum
lazy from collections.abc import Sequence
lazy from datetime import date
lazy from decimal import Decimal

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QHeaderView, QLineEdit, QWidget
from src.utilities.not_none import not_none
from src.views import colors, icons
from src.views.base_classes.custom_widget import CustomWidget
from src.views.constants import (
    SecuritiesOverviewTreeColumn,
    SecurityTableColumn,
    ValueTableColumn,
)
from src.views.ui_files.forms.Ui_security_form import Ui_SecurityForm
from src.views.utilities.helper_functions import calculate_table_width
from src.views.widgets.charts.date_line_chart_view import DateLineChartView


class PerformanceStats(Enum):
    TOTAL = "Total (T)"
    REALIZED = "Realized (R)"
    UNREALIZED = "Unrealized (U)"
    ALL = "All (T, R, U)"


class SecurityForm(CustomWidget, Ui_SecurityForm):
    signal_add_security = pyqtSignal()
    signal_edit_security = pyqtSignal()
    signal_remove_security = pyqtSignal()

    signal_add_price = pyqtSignal()
    signal_edit_price = pyqtSignal()
    signal_remove_prices = pyqtSignal()
    signal_load_price_data = pyqtSignal()

    signal_manage_search_text_changed = pyqtSignal(str)
    signal_overview_search_text_changed = pyqtSignal(str)
    signal_security_selection_changed = pyqtSignal()
    signal_price_selection_changed = pyqtSignal()
    signal_security_table_double_clicked = pyqtSignal()
    signal_price_table_double_clicked = pyqtSignal()
    signal_update_quotes = pyqtSignal()
    signal_overview_column_settings_changed = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent=parent)
        self.setupUi(self)
        self.setWindowFlag(Qt.WindowType.Window)
        self.setWindowIcon(icons.security)

        self.actionAdd_Security.triggered.connect(self.signal_add_security.emit)
        self.actionRemove_Security.triggered.connect(self.signal_remove_security.emit)
        self.actionEdit_Security.triggered.connect(self.signal_edit_security.emit)

        self.addToolButton.setDefaultAction(self.actionAdd_Security)
        self.removeToolButton.setDefaultAction(self.actionRemove_Security)
        self.editToolButton.setDefaultAction(self.actionEdit_Security)

        self.actionAdd_Security.setIcon(icons.add)
        self.actionRemove_Security.setIcon(icons.remove)
        self.actionEdit_Security.setIcon(icons.edit)
        self.actionUpdate_Quotes.setIcon(icons.refresh)

        self.actionAdd_Price.setIcon(icons.add)
        self.actionEdit_Price.setIcon(icons.edit)
        self.actionRemove_Price.setIcon(icons.remove)
        self.actionLoad_Price_Data.setIcon(icons.open_file)

        self.actionAdd_Price.triggered.connect(self.signal_add_price.emit)
        self.actionEdit_Price.triggered.connect(self.signal_edit_price.emit)
        self.actionRemove_Price.triggered.connect(self.signal_remove_prices.emit)
        self.actionLoad_Price_Data.triggered.connect(self.signal_load_price_data.emit)
        self.actionUpdate_Quotes.triggered.connect(self.signal_update_quotes.emit)

        self.addPriceToolButton.setDefaultAction(self.actionAdd_Price)
        self.editPriceToolButton.setDefaultAction(self.actionEdit_Price)
        self.removePriceToolButton.setDefaultAction(self.actionRemove_Price)
        self.loadPriceDataToolButton.setDefaultAction(self.actionLoad_Price_Data)
        self.updateQuotesToolButton.setDefaultAction(self.actionUpdate_Quotes)

        self.manageSearchLineEdit.addAction(
            icons.magnifier, QLineEdit.ActionPosition.LeadingPosition
        )
        self.manageSearchLineEdit.textChanged.connect(
            self.signal_manage_search_text_changed.emit
        )
        self.overviewSearchLineEdit.addAction(
            icons.magnifier, QLineEdit.ActionPosition.LeadingPosition
        )
        self.overviewSearchLineEdit.textChanged.connect(
            self.signal_overview_search_text_changed.emit
        )

        self.actionExpand_All.setIcon(icons.expand)
        self.actionCollapse_All.setIcon(icons.collapse)

        self.actionExpand_All.triggered.connect(self.treeView.expandAll)
        self.actionCollapse_All.triggered.connect(self.treeView.collapseAll)

        self.expandAllToolButton.setDefaultAction(self.actionExpand_All)
        self.collapseAllToolButton.setDefaultAction(self.actionCollapse_All)

        background = colors.get_tab_widget_background()

        self.chart_widget = DateLineChartView(self, background)
        self.securityPriceHorizontalLayout.addWidget(self.chart_widget)
        self.securityPriceHorizontalLayout.setStretchFactor(self.chart_widget, 100)
        self.securityPriceHorizontalLayout.setStretchFactor(
            self.securityPriceVerticalLayout, 1
        )

        height = not_none(self.tabWidget.currentWidget()).height()
        self.splitter.setSizes([200, height - 200])

        not_none(self.securityTableView.horizontalHeader()).setSortIndicatorClearable(
            True
        )
        not_none(
            self.securityPriceTableView.horizontalHeader()
        ).setSortIndicatorClearable(True)
        not_none(self.treeView.header()).setSortIndicatorClearable(True)

        self.securityTableView.doubleClicked.connect(
            self.signal_security_table_double_clicked.emit
        )
        self.securityPriceTableView.doubleClicked.connect(
            self.signal_price_table_double_clicked.emit
        )

        self.statsTypeComboBox.currentTextChanged.connect(
            self.signal_overview_column_settings_changed.emit
        )
        self.nativeCurrencyStatsCheckBox.stateChanged.connect(
            self.signal_overview_column_settings_changed.emit
        )
        self.detailedStatsCheckBox.stateChanged.connect(
            self.signal_overview_column_settings_changed.emit
        )

        for option in PerformanceStats:
            self.statsTypeComboBox.addItem(option.value)

        self.statsTypeComboBox.setCurrentText(PerformanceStats.TOTAL.value)

    @property
    def performance_stats(self) -> PerformanceStats:
        return PerformanceStats(self.statsTypeComboBox.currentText())

    @property
    def native_currency_stats(self) -> bool:
        return self.nativeCurrencyStatsCheckBox.isChecked()

    @property
    def detailed_stats(self) -> bool:
        return self.detailedStatsCheckBox.isChecked()

    @property
    def is_overview_tab_selected(self) -> bool:
        return self.tabWidget.currentWidget() == self.securitiesOverviewTab

    @property
    def is_manage_tab_selected(self) -> bool:
        return self.tabWidget.currentWidget() == self.manageSecuritiesTab

    def load_chart_data(
        self,
        x: Sequence[date],
        y: Sequence[float | Decimal],
        title: str,
        y_label: str,
        y_unit: str,
        y_decimals: int,
    ) -> None:
        self.chart_widget.load_data(
            x, y, title, y_label, y_unit=y_unit, y_decimals=y_decimals
        )
        self.update_price_table_width()

    def enable_security_table_actions(self, *, is_security_selected: bool) -> None:
        self.actionRemove_Security.setEnabled(is_security_selected)
        self.actionEdit_Security.setEnabled(is_security_selected)

    def set_price_actions(
        self,
        *,
        is_security_selected: bool,
        is_price_selected: bool,
        is_single_price_selected: bool,
    ) -> None:
        self.actionAdd_Price.setEnabled(is_security_selected)
        self.actionEdit_Price.setEnabled(
            is_security_selected and is_single_price_selected
        )
        self.actionRemove_Price.setEnabled(is_security_selected and is_price_selected)
        self.actionLoad_Price_Data.setEnabled(is_security_selected)

    def finalize_setup(self) -> None:
        not_none(self.securityTableView.horizontalHeader()).setStretchLastSection(False)
        for column in SecurityTableColumn:
            not_none(self.securityTableView.horizontalHeader()).setSectionResizeMode(
                column,
                QHeaderView.ResizeMode.ResizeToContents,
            )

        not_none(self.securityTableView.selectionModel()).selectionChanged.connect(
            self.signal_security_selection_changed.emit
        )
        self.securityTableView.sortByColumn(0, Qt.SortOrder.AscendingOrder)

        not_none(self.treeView.header()).setStretchLastSection(False)
        for column in SecuritiesOverviewTreeColumn:
            not_none(self.treeView.header()).setSectionResizeMode(
                column,
                QHeaderView.ResizeMode.ResizeToContents,
            )

        not_none(self.securityPriceTableView.horizontalHeader()).setStretchLastSection(
            False
        )
        not_none(self.securityPriceTableView.horizontalHeader()).setSectionResizeMode(
            ValueTableColumn.DATE,
            QHeaderView.ResizeMode.ResizeToContents,
        )
        not_none(self.securityPriceTableView.horizontalHeader()).setSectionResizeMode(
            ValueTableColumn.VALUE,
            QHeaderView.ResizeMode.Stretch,
        )
        not_none(self.securityPriceTableView.selectionModel()).selectionChanged.connect(
            self.signal_price_selection_changed.emit
        )

    def refresh_tree_view(self) -> None:
        for column in SecuritiesOverviewTreeColumn:
            self.treeView.resizeColumnToContents(column)

    def update_price_table_width(self) -> None:
        self.securityPriceTableView.resizeColumnsToContents()

        price_table_width = calculate_table_width(self.securityPriceTableView)
        self.securityPriceTableView.setFixedWidth(price_table_width + 25)
        not_none(self.securityPriceTableView.horizontalHeader()).setSectionResizeMode(
            ValueTableColumn.VALUE,
            QHeaderView.ResizeMode.Stretch,
        )
