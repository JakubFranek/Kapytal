from typing import Any

from PyQt6.QtCore import QAbstractItemModel, QAbstractListModel, QModelIndex, Qt

SORT_ROLE = Qt.ItemDataRole.UserRole


def get_rows(
    model: QAbstractItemModel,
    role: int = Qt.ItemDataRole.DisplayRole,
    parent: QModelIndex | None = None,
) -> list[list[Any]]:
    """Returns the data of all cells. In a tree, children follow their parent."""

    if parent is None:
        parent = QModelIndex()
    # columnCount of a list model is private
    is_list = isinstance(model, QAbstractListModel)
    columns = range(1 if is_list else model.columnCount(parent))
    rows: list[list[Any]] = []
    for row in range(model.rowCount(parent)):
        indexes = [model.index(row, column, parent) for column in columns]
        rows.append([model.data(index, role) for index in indexes])
        rows.extend(get_rows(model, role, indexes[0]))
    return rows


def get_headers(
    model: QAbstractItemModel,
    orientation: Qt.Orientation = Qt.Orientation.Horizontal,
) -> list[Any]:
    count = (
        model.columnCount(QModelIndex())
        if orientation == Qt.Orientation.Horizontal
        else model.rowCount(QModelIndex())
    )
    return [
        model.headerData(section, orientation, Qt.ItemDataRole.DisplayRole)
        for section in range(count)
    ]
