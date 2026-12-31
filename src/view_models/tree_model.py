from abc import abstractmethod
from typing import overload

from PyQt6.QtCore import QAbstractItemModel, QModelIndex, QObject


class TreeModel(QAbstractItemModel):
    """Base class of tree models. Qt declares two methods called 'parent', one for
    the parent index of an item and one for the parent object of the model."""

    @overload
    def parent(self, child: QModelIndex, /) -> QModelIndex: ...
    @overload
    def parent(self, /) -> QObject | None: ...
    def parent(
        self, child: QModelIndex | None = None, /
    ) -> QModelIndex | QObject | None:
        if child is None:
            return super().parent()
        return self._get_parent_index(child)

    @abstractmethod
    def _get_parent_index(self, child: QModelIndex, /) -> QModelIndex: ...
