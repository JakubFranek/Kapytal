from enum import Enum, auto
from typing import Any
lazy from uuid import UUID

from src.models.custom_exceptions import NotFoundError
from src.models.mixins.name_mixin import NameMixin
from src.models.mixins.uuid_mixin import UUIDMixin


class InvalidAttributeError(ValueError):
    """Raised when invalid Attribute is supplied."""


class InvalidCategoryError(ValueError):
    """Raised when invalid Category is supplied."""


class InvalidCategoryTypeError(ValueError):
    """Raised when Category.type_ is incompatible with given CashTransaction.type_."""


class AttributeType(Enum):
    TAG = auto()
    PAYEE = auto()


class CategoryType(Enum):
    INCOME = "Income"
    EXPENSE = "Expense"
    DUAL_PURPOSE = "Dual-Purpose"


class Attribute(NameMixin):
    __slots__ = ("_allow_colon", "_allow_slash", "_name", "_type")
    _name: str

    ALLOW_SLASH = True

    def __init__(self, name: str, type_: AttributeType) -> None:
        super().__init__(name=name)
        if name.lower() == "total":
            raise ValueError("The word 'Total' is reserved for Reports.")

        if not isinstance(type_, AttributeType):
            raise TypeError("Attribute.type_ must be an AttributeType.")
        self._type = type_

    @property
    def type_(self) -> AttributeType:
        return self._type

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Attribute):
            return NotImplemented
        return self._name == other._name and self._type == other._type

    def __hash__(self) -> int:
        return hash((self._name, self._type))

    def __repr__(self) -> str:
        return f"Attribute('{self._name}', {self._type.name})"

    def __str__(self) -> str:
        return self._name


class Category(NameMixin, UUIDMixin):
    __slots__ = (
        "_allow_colon",
        "_allow_slash",
        "_children",
        "_name",
        "_parent",
        "_type",
        "_uuid",
    )
    _name: str
    _uuid: UUID
    _type: CategoryType
    _parent: Category | None
    _children: list[Category]

    def __init__(
        self, name: str, type_: CategoryType, parent: Category | None = None
    ) -> None:
        super().__init__(name)
        if name.lower() == "total":
            raise ValueError("The word 'Total' is reserved for Reports.")

        if not isinstance(type_, CategoryType):
            raise TypeError("Category.type_ must be a CategoryType.")
        self._type = type_
        self._children = []
        self._parent = None
        if parent is not None:
            self.parent = parent

    @property
    def parent(self) -> Category | None:
        return self._parent

    @parent.setter
    def parent(self, parent: Category | None) -> None:
        if parent is not None:
            if not isinstance(parent, Category):
                raise TypeError("Category.parent must be a Category or None.")
            if parent.type_ != self.type_:
                raise ValueError(
                    "The type_ of parent Category must match the type_ "
                    "of this Category."
                )

        if self._parent is parent:
            return
        if self._parent is not None:
            self._parent._remove_child(self)  # noqa: SLF001
        self._parent = parent
        if parent is not None:
            parent._add_child(self)  # noqa: SLF001

    @property
    def children(self) -> tuple[Category, ...]:
        return tuple(self._children)

    @property
    def type_(self) -> CategoryType:
        return self._type

    @property
    def path(self) -> str:
        if self._parent is None:
            return self._name
        return f"{self._parent.path}/{self._name}"

    @property
    def ancestors(self) -> frozenset[Category]:
        result: set[Category] = set()
        node = self._parent
        while node is not None:
            result.add(node)
            node = node.parent
        return frozenset(result)

    @property
    def descendants(self) -> frozenset[Category]:
        if not self._children:
            return frozenset()
        result = set(self._children)
        for child in self._children:
            result |= child.descendants
        return frozenset(result)

    def __repr__(self) -> str:
        return f"Category('{self.path}', {self._type.name})"

    def is_ancestor_of(self, category: Category) -> bool:
        """Check if this Category is an ancestor of the parameter Category."""
        return self in category.ancestors

    def is_descendant_of(self, category: Category) -> bool:
        """Check if this Category is a descendant of the parameter Category."""
        return category in self.ancestors

    def _add_child(self, child: Category, index: int | None = None) -> None:
        """Internal: use node.parent = ... instead."""
        if child in self._children:
            return
        if index is None:
            self._children.append(child)
        else:
            if index < 0:
                raise ValueError("Parameter 'index' must not be negative.")
            self._children.insert(index, child)

    def _remove_child(self, child: Category) -> None:
        """Internal: use node.parent = ... instead."""
        try:
            self._children.remove(child)
        except ValueError as err:
            raise NotFoundError(
                "Parameter 'child' not in this Category's children."
            ) from err

    def set_child_index(self, child: Category, index: int) -> None:
        if index < 0:
            raise ValueError("Parameter 'index' must not be negative.")
        current_index = self.get_child_index(child)
        if current_index == index:
            return
        self._children.pop(current_index)
        self._children.insert(index, child)

    def get_child_index(self, child: Category) -> int:
        try:
            return self._children.index(child)
        except ValueError as err:
            raise NotFoundError(
                "Parameter 'child' not in this Category's children."
            ) from err

    def serialize(self) -> dict[str, Any]:
        index = self._parent.get_child_index(self) if self._parent is not None else None
        return {
            "datatype": "Category",
            "path": self.path,
            "type": self._type.name,
            "index": index,
        }

    @classmethod
    def deserialize(
        cls, data: dict[str, Any], categories: dict[str, Category]
    ) -> Category:
        path: str = data["path"]
        parent_path, _, name = path.rpartition("/")
        type_ = CategoryType[data["type"]]
        index: int | None = data["index"]
        obj = cls(name, type_)
        if parent_path:
            parent = categories[parent_path]
            obj.parent = parent
            if index is not None:
                parent.set_child_index(obj, index)
        return obj
