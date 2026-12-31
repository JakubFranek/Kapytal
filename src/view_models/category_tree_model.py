import unicodedata
from dataclasses import dataclass
from typing import Self
lazy from collections.abc import Sequence
lazy from collections.abc import Set as AbstractSet
lazy from uuid import UUID

from PyQt6.QtCore import QAbstractItemModel, QModelIndex, QSortFilterProxyModel, Qt
from src.view_models.tree_model import TreeModel
from src.views import colors
from src.views.constants import CategoryTreeColumn
lazy from PyQt6.QtGui import QBrush
lazy from PyQt6.QtWidgets import QTreeView
lazy from src.models.base_classes.transaction import Transaction
lazy from src.models.model_objects.attributes import Category
lazy from src.models.model_objects.currency_objects import CashAmount
lazy from src.models.statistics.category_stats import CategoryStats

ALIGNMENT_RIGHT = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
COLUMN_HEADERS: dict[int, str] = {
    CategoryTreeColumn.NAME: "Name",
    CategoryTreeColumn.TRANSACTIONS: "Transactions",
    CategoryTreeColumn.BALANCE: "Balance",
}
COLUMNS_NUMBERS = {
    CategoryTreeColumn.TRANSACTIONS,
    CategoryTreeColumn.BALANCE,
}


@dataclass
class CategoryTreeNode:
    name: str
    path: str
    transactions_self: int
    transactions_total: int
    transactions: AbstractSet[Transaction]
    balance: CashAmount | None
    parent: Self | None
    children: list[Self]
    uuid: UUID
    # TODO: replace stats attributes with CategoryStats attribute directly
    # and maybe uuid won't be needed anymore?

    def __repr__(self) -> str:
        return f"CategoryTreeNode({self.path})"


def sync_nodes(
    nodes: dict[UUID, CategoryTreeNode],
    flat_categories: Sequence[Category],
    category_stats: dict[Category, CategoryStats],
) -> tuple[CategoryTreeNode, ...]:
    new_nodes: list[CategoryTreeNode] = []

    for category in flat_categories:
        stats = category_stats[category]
        node = get_node(category, nodes)
        parent_node = get_node(category.parent, nodes)
        if node is None:
            node = CategoryTreeNode(
                category.name,
                category.path,
                stats.transactions_self,
                stats.transactions_total,
                stats.transactions,
                stats.balance,
                parent_node,
                [],
                category.uuid,
            )
        else:
            node.name = category.name
            node.path = category.path
            node.transactions_self = stats.transactions_self
            node.transactions_total = stats.transactions_total
            node.transactions = stats.transactions
            node.balance = stats.balance
            node.parent = parent_node
            node.children = []
        if parent_node is not None:
            parent_node.children.append(node)
        if node.uuid not in nodes:
            nodes[node.uuid] = node
        new_nodes.append(node)
    return tuple(new_nodes)


def get_node(
    category: Category | None, nodes: dict[UUID, CategoryTreeNode]
) -> CategoryTreeNode | None:
    if category is None:
        return None
    try:
        return nodes[category.uuid]
    except KeyError:
        return None


class CategoryTreeModel(TreeModel):
    def __init__(
        self,
        tree_view: QTreeView,
        proxy: QSortFilterProxyModel,
    ) -> None:
        super().__init__()
        self._tree_view = tree_view
        self._proxy = proxy
        self._category_dict: dict[UUID, Category] = {}
        self._node_dict: dict[UUID, CategoryTreeNode] = {}
        self._root_nodes: tuple[CategoryTreeNode, ...] = ()

    def load_data(
        self,
        flat_categories: Sequence[Category],
        category_stats: dict[Category, CategoryStats],
    ) -> None:
        nodes = sync_nodes(self._node_dict, flat_categories, category_stats)
        self._root_nodes = tuple(node for node in nodes if node.parent is None)
        self._category_dict = {category.uuid: category for category in flat_categories}
        self._node_dict = {node.uuid: node for node in nodes}

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if parent.isValid():
            if parent.column() != 0:
                return 0
            node: CategoryTreeNode = parent.internalPointer()
            return len(node.children)
        return len(self._root_nodes)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 3 if not parent.isValid() or parent.column() == 0 else 0

    def index(
        self, row: int, column: int, parent: QModelIndex = QModelIndex()
    ) -> QModelIndex:
        if not self.hasIndex(row, column, parent):
            return QModelIndex()

        if not parent or not parent.isValid():
            _parent = None
        else:
            _parent: CategoryTreeNode = parent.internalPointer()

        child = self._root_nodes[row] if _parent is None else _parent.children[row]
        if child:
            return QAbstractItemModel.createIndex(self, row, column, child)
        return QModelIndex()

    def _get_parent_index(self, child: QModelIndex) -> QModelIndex:
        if not child.isValid():
            return QModelIndex()

        _child: CategoryTreeNode = child.internalPointer()
        parent = _child.parent
        if parent is None:
            return QModelIndex()
        grandparent = parent.parent
        if grandparent is None:
            parent_row = self._root_nodes.index(parent)
        else:
            parent_row = grandparent.children.index(parent)
        return QAbstractItemModel.createIndex(self, parent_row, 0, parent)

    def headerData(
        self,
        section: int,
        orientation: Qt.Orientation,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> str | int | None:
        if role == Qt.ItemDataRole.TextAlignmentRole:
            return Qt.AlignmentFlag.AlignCenter
        if role == Qt.ItemDataRole.DisplayRole:
            if orientation == Qt.Orientation.Horizontal:
                return COLUMN_HEADERS[section]
            return str(section)
        return None

    def data(
        self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole
    ) -> str | int | float | QBrush | Qt.AlignmentFlag | None:
        if not index.isValid():
            return None

        column = index.column()
        node: CategoryTreeNode = index.internalPointer()

        if role == Qt.ItemDataRole.DisplayRole:
            return self._get_display_role_data(column, node)
        if role == Qt.ItemDataRole.UserRole:
            return self._get_user_role_data(column, node)  # sort role
        if role == Qt.ItemDataRole.UserRole + 1 and column == CategoryTreeColumn.NAME:
            return node.path  # filter role
        if role == Qt.ItemDataRole.TextAlignmentRole and column in COLUMNS_NUMBERS:
            return ALIGNMENT_RIGHT
        if (
            role == Qt.ItemDataRole.ToolTipRole
            and column == CategoryTreeColumn.TRANSACTIONS
        ):
            return (
                "Number outside of parentheses is the number of Transactions\n"
                "containing the Category and/or its children Categories.\n"
                "Number in parentheses is the number of Transactions containing\n"
                "the Category directly, excluding its children."
            )
        if role == Qt.ItemDataRole.ForegroundRole:
            return self._get_foreground_role_data(column, node)
        return None

    def _get_display_role_data(
        self, column: int, node: CategoryTreeNode
    ) -> str | int | None:
        if column == CategoryTreeColumn.NAME:
            return node.name
        if column == CategoryTreeColumn.TRANSACTIONS:
            if len(node.children) == 0:
                return node.transactions_total
            if node.transactions_self > 0:
                return f"{node.transactions_total} ({node.transactions_self})"
            return f"{node.transactions_total}"
        if column == CategoryTreeColumn.BALANCE:
            return node.balance.to_str_rounded() if node.balance is not None else None
        return None

    def _get_user_role_data(
        self, column: int, node: CategoryTreeNode
    ) -> str | int | float | None:
        if column == CategoryTreeColumn.NAME:
            return unicodedata.normalize("NFD", node.name)
        if column == CategoryTreeColumn.TRANSACTIONS:
            return node.transactions_total
        if column == CategoryTreeColumn.BALANCE:
            return (
                float(node.balance.value_normalized)
                if node.balance is not None
                else None
            )
        return None

    def _get_foreground_role_data(
        self, column: int, node: CategoryTreeNode
    ) -> QBrush | None:
        if column != CategoryTreeColumn.BALANCE:
            return None
        if node.balance is None:
            return None
        if node.balance.is_positive():
            return colors.get_green_brush()
        if node.balance.is_negative():
            return colors.get_red_brush()
        return colors.get_gray_brush()

    def pre_add(self, parent: Category | None, index: int) -> None:
        parent_index = self.get_index_from_item(parent)
        self.beginInsertRows(parent_index, index, index)

    def post_add(self) -> None:
        self.endInsertRows()

    def pre_reset_model(self) -> None:
        self.beginResetModel()

    def post_reset_model(self) -> None:
        self.endResetModel()

    def pre_remove_item(self, item: Category) -> None:
        index = self.get_index_from_item(item)
        self.beginRemoveRows(index.parent(), index.row(), index.row())

    def post_remove_item(self) -> None:
        self.endRemoveRows()

    def pre_move_item(
        self,
        previous_parent: Category | None,
        previous_index: int,
        new_parent: Category | None,
        new_index: int,
    ) -> None:
        previous_parent_index = self.get_index_from_item(previous_parent)
        new_parent_index = self.get_index_from_item(new_parent)
        # Index must be limited to valid indexes
        if new_parent is None:
            new_index = min(new_index, len(self._root_nodes))
        elif new_index > len(new_parent.children):
            new_index = len(new_parent.children)
        if previous_parent == new_parent and new_index > previous_index:
            new_index += 1
        self.beginMoveRows(
            previous_parent_index,
            previous_index,
            previous_index,
            new_parent_index,
            new_index,
        )

    def post_move_item(self) -> None:
        self.endMoveRows()

    def get_selected_category(self) -> Category | None:
        node = self._get_selected_node()
        return self._get_item_from_node(node) if node is not None else None

    def get_selected_category_transactions(self) -> AbstractSet[Transaction] | None:
        node = self._get_selected_node()
        return node.transactions if node is not None else None

    def get_index_from_item(self, item: Category | None) -> QModelIndex:
        if item is None:
            return QModelIndex()
        node = self._get_node_from_item(item)
        parent_node = node.parent
        if parent_node is None:
            row = self._root_nodes.index(node)
        else:
            row = parent_node.children.index(node)
        return QAbstractItemModel.createIndex(self, row, 0, node)

    def _get_item_from_node(self, node: CategoryTreeNode) -> Category:
        try:
            return self._category_dict[node.uuid]
        except KeyError as exc:
            raise ValueError(
                f"Category for node path='{node.path}' not found."
            ) from exc

    def _get_node_from_item(self, item: Category) -> CategoryTreeNode:
        try:
            return self._node_dict[item.uuid]
        except KeyError as exc:
            raise ValueError(
                f"Node for Category path='{item.path}' not found."
            ) from exc

    def _get_selected_node(self) -> CategoryTreeNode | None:
        proxy_indexes = self._tree_view.selectedIndexes()
        source_indexes = [self._proxy.mapToSource(index) for index in proxy_indexes]
        if len(source_indexes) == 0:
            return None
        return source_indexes[0].internalPointer()
