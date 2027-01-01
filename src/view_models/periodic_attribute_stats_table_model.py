from dataclasses import dataclass, field
from decimal import Decimal
from typing import Self
lazy from collections.abc import Collection
lazy from collections.abc import Set as AbstractSet

from PyQt6.QtCore import QAbstractTableModel, QModelIndex, QSortFilterProxyModel, Qt
from src.models.custom_exceptions import InvalidOperationError
from src.views import colors
from src.views.fonts import get_font
lazy from PyQt6.QtGui import QBrush, QFont
lazy from PyQt6.QtWidgets import QTableView
lazy from src.models.base_classes.transaction import Transaction
lazy from src.models.model_objects.attributes import Attribute
lazy from src.models.statistics.attribute_stats import AttributeStats
lazy from src.models.statistics.common_classes import TransactionBalance

ALIGNMENT_RIGHT = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter


@dataclass
class Cell:
    value: Decimal
    transactions: AbstractSet[Transaction] = field(default_factory=frozenset)

    def __add__(self, other: Self) -> Cell:
        if other == 0:
            return self
        return Cell(
            self.value + other.value,
            self.transactions | other.transactions,
        )


class PeriodicAttributeStatsTableModel(QAbstractTableModel):
    def __init__(
        self,
        view: QTableView,
        proxy: QSortFilterProxyModel,
    ) -> None:
        super().__init__()
        self._view = view
        self._proxy = proxy

    def load_periodic_attribute_stats(
        self,
        periodic_stats: dict[str, tuple[AttributeStats, ...]],
        periodic_totals: dict[str, TransactionBalance],
        attribute_averages: dict[Attribute, TransactionBalance],
        attribute_totals: dict[Attribute, TransactionBalance],
    ) -> None:
        self._rows: list[list[Cell]] = []
        periods = list(periodic_stats.keys())
        self._column_headers: tuple[str, ...] = (*periods, "Average", "Σ Total")

        attributes = frozenset(
            item.attribute for stats in periodic_stats.values() for item in stats
        )
        attributes = sorted(attributes, key=lambda x: x.name)
        self._row_headers = tuple(
            [attribute.name for attribute in attributes] + ["Σ Total"]
        )
        for attribute in attributes:
            row: list[Cell] = []
            for stats in periodic_stats.values():
                stat = _get_attribute_stats(stats, attribute.name)
                if stat is not None:
                    row.append(
                        Cell(stat.known_balance.value_rounded, stat.transactions)
                    )
                else:
                    row.append(Cell(Decimal(0)))
            row.append(
                Cell(
                    attribute_averages[attribute].balance.value_rounded,
                    attribute_averages[attribute].transactions,
                )
            )
            row.append(
                Cell(
                    attribute_totals[attribute].balance.value_rounded,
                    attribute_totals[attribute].transactions,
                )
            )
            self._rows.append(row)

        periodic_totals_row = [
            Cell(
                periodic_totals[period].balance.value_rounded,
                periodic_totals[period].transactions,
            )
            for period in periodic_totals
        ]
        average_sum = sum((row[-2] for row in self._rows), Cell(Decimal(0)))
        total_sum = sum((row[-1] for row in self._rows), Cell(Decimal(0)))
        periodic_totals_row.append(average_sum)
        periodic_totals_row.append(total_sum)
        self._rows.append(periodic_totals_row)

        self.TOTAL_COLUMN_INDEX = len(self._column_headers) - 1
        self.AVERAGE_COLUMN_INDEX = len(self._column_headers) - 2
        self.TOTAL_ROW_INDEX = len(self._row_headers) - 1

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if isinstance(parent, QModelIndex) and parent.isValid():
            return 0
        return len(self._rows)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if not hasattr(self, "_column_count"):
            self._column_count = len(self._column_headers)
        return self._column_count

    def headerData(
        self,
        section: int,
        orientation: Qt.Orientation,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> str | QFont | None:
        if role == Qt.ItemDataRole.DisplayRole:
            if orientation == Qt.Orientation.Horizontal:
                return self._column_headers[section]
            return self._row_headers[section]
        if role == Qt.ItemDataRole.FontRole:
            if (
                orientation == Qt.Orientation.Vertical
                and section == self.TOTAL_ROW_INDEX
            ):
                return get_font(bold=True)
            if orientation == Qt.Orientation.Horizontal:
                if section == self.AVERAGE_COLUMN_INDEX:
                    return get_font(overline=True)
                if section == self.TOTAL_COLUMN_INDEX:
                    return get_font(bold=True)
        return None

    def data(
        self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole
    ) -> str | Qt.AlignmentFlag | QFont | QBrush | float | int | None:
        if not index.isValid():
            return None

        row = index.row()
        column = index.column()
        if role == Qt.ItemDataRole.DisplayRole:
            return self._get_display_role_data(row, column)
        if role == Qt.ItemDataRole.UserRole:
            value = self._rows[row][column].value
            return float("-inf") if value.is_nan() else float(value)
        if role == Qt.ItemDataRole.UserRole + 1:
            return self._row_headers[row]
        if role == Qt.ItemDataRole.TextAlignmentRole:
            return ALIGNMENT_RIGHT
        if role == Qt.ItemDataRole.ForegroundRole:
            return self._get_foreground_role_data(self._rows[row][column].value)
        if role == Qt.ItemDataRole.FontRole:
            return self._get_font_role_data(row, column)
        return None

    def _get_display_role_data(self, row: int, column: int) -> str | None:
        if column == self.TOTAL_COLUMN_INDEX or row == self.TOTAL_ROW_INDEX:
            prefix = "Σ "
        else:
            prefix = ""
        return prefix + f"{self._rows[row][column].value:n}"

    def _get_foreground_role_data(self, amount: Decimal) -> QBrush | None:
        if amount.is_nan():
            return colors.get_gray_brush()
        if amount > 0:
            return colors.get_green_brush()
        if amount < 0:
            return colors.get_red_brush()
        return colors.get_gray_brush()

    def _get_font_role_data(self, row: int, column: int) -> QFont | None:
        if row == self.TOTAL_ROW_INDEX:
            if column == self.AVERAGE_COLUMN_INDEX:
                return get_font(bold=True, overline=True)
            return get_font(bold=True)
        if column == self.TOTAL_COLUMN_INDEX:
            return get_font(bold=True)
        if column == self.AVERAGE_COLUMN_INDEX:
            return get_font(overline=True)
        return None

    def pre_reset_model(self) -> None:
        self._view.setSortingEnabled(False)
        self.beginResetModel()

    def post_reset_model(self) -> None:
        self.endResetModel()
        self._view.setSortingEnabled(True)

    def get_selected_transactions(
        self,
    ) -> tuple[tuple[Transaction, ...], str, str]:
        """Returns a tuple of selected Transactions, period and name."""
        indexes = self._view.selectedIndexes()
        if len(indexes) != 1:
            raise InvalidOperationError(
                "Transactions can be shown for only for exactly one Attribute."
            )
        index = indexes[0]
        if self._proxy:
            index = self._proxy.mapToSource(index)

        cell: Cell = self._rows[index.row()][index.column()]
        return (
            tuple(cell.transactions),
            self._column_headers[index.column()],
            self._row_headers[index.row()],
        )


def _get_attribute_stats(
    stats: Collection[AttributeStats], attribute_name: str
) -> AttributeStats | None:
    for _stats in stats:
        if _stats.attribute.name == attribute_name:
            return _stats
    return None
