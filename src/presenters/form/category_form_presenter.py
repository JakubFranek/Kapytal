import logging
from contextlib import nullcontext
from typing import Any

from PyQt6.QtCore import QSortFilterProxyModel, Qt
from src.models.custom_exceptions import NotFoundError
from src.models.model_objects.attributes import Category, CategoryType
from src.models.statistics.category_stats import (
    calculate_category_stats,
)
from src.presenters.utilities.event import Event
from src.presenters.utilities.handle_exception import handle_exception
from src.view_models.category_tree_model import CategoryTreeModel
from src.views.dialogs.busy_dialog import busy_indicator
from src.views.dialogs.category_dialog import CategoryDialog
lazy from src.models.record_keeper import RecordKeeper
lazy from src.models.statistics.category_stats import CategoryStats
lazy from src.presenters.form.transaction_table_form_presenter import (
    TransactionTableFormPresenter,
)
lazy from src.views.forms.category_form import CategoryForm

BUSY_DIALOG_TRANSACTION_LIMIT = 20_000


class CategoryFormPresenter:
    def __init__(
        self,
        view: CategoryForm,
        record_keeper: RecordKeeper,
        transaction_table_form_presenter: TransactionTableFormPresenter,
    ) -> None:
        self._view = view
        self._record_keeper = record_keeper
        self._transaction_table_form_presenter = transaction_table_form_presenter

        self.event_data_changed = Event()

        self._initialize_models()
        self._initialize_signals()
        self._view.finalize_setup()
        self._load_stats(self._calculate_stats())

    def load_record_keeper(self, record_keeper: RecordKeeper) -> None:
        self._record_keeper = record_keeper
        self._recalculate_data = True

    def data_changed(self) -> None:
        self._recalculate_data = True

    def show_form(self) -> None:
        if self._recalculate_data:
            self._reset_model()

        if not self._recalculate_data:  # still True after a failed calculation
            self._view.show_form()

    def _reset_model(self) -> None:
        category_stats = self._try_to_calculate_stats()
        if category_stats is None:
            return
        self._model_income.pre_reset_model()
        self._model_expense.pre_reset_model()
        self._model_dual_purpose.pre_reset_model()
        self._load_stats(category_stats)
        self._model_income.post_reset_model()
        self._model_expense.post_reset_model()
        self._model_dual_purpose.post_reset_model()

    def _try_to_calculate_stats(self) -> dict[Category, CategoryStats] | None:
        """Shows a message and returns None if the stats cannot be calculated."""

        try:
            return self._calculate_stats()
        except Exception as exception:
            handle_exception(exception)
            return None

    def _calculate_stats_after_change(self) -> dict[Category, CategoryStats] | None:
        """Must be called after the data was changed, but before the model starts to
        add, move or remove a row, because it could not finish that without the stats.
        If they cannot be calculated, the form is closed and None is returned."""

        stats = self._try_to_calculate_stats()
        if stats is None:
            self._view.close()
            self.event_data_changed()
            self._recalculate_data = True
        return stats

    def _calculate_stats(self) -> dict[Category, CategoryStats]:
        relevant_transactions = (
            self._record_keeper.cash_transactions
            + self._record_keeper.refund_transactions
        )
        no_of_transactions = len(self._record_keeper.transactions)
        with (
            busy_indicator(self._view, "Calculating Category stats, please wait...")
            if no_of_transactions >= BUSY_DIALOG_TRANSACTION_LIMIT
            else nullcontext()
        ):
            return calculate_category_stats(
                relevant_transactions,
                self._record_keeper.base_currency,
                self._record_keeper.categories,
            )

    def _load_stats(self, category_stats: dict[Category, CategoryStats]) -> None:
        self._model_income.load_data(
            self._record_keeper.income_categories, category_stats
        )
        self._model_expense.load_data(
            self._record_keeper.expense_categories, category_stats
        )
        self._model_dual_purpose.load_data(
            self._record_keeper.dual_purpose_categories, category_stats
        )
        self._recalculate_data = False

    def _expand_all_below(self) -> None:
        tree_view = self._view.get_current_tree_view()
        indexes = tree_view.selectedIndexes()
        if len(indexes) == 0:
            raise ValueError("No index to expand recursively selected.")
        tree_view.expandRecursively(indexes[0])

    def _run_dialog(self, *, edit: bool) -> None:
        model = self._get_current_model()
        selected_item = model.get_selected_category()
        type_ = self._view.category_type
        flat_categories = self._get_flat_categories_for_type(type_)
        paths = [category.path + "/" for category in flat_categories]

        self._dialog = CategoryDialog(
            parent=self._view,
            type_=type_.value,
            paths=paths,
            edit=edit,
        )
        self._dialog.signal_path_changed.connect(self._update_dialog_position_limits)

        if edit:
            if selected_item is None:
                raise ValueError("Cannot edit an unselected item.")
            self._dialog.signal_ok.connect(self._edit_category)
            self._dialog.current_path = selected_item.path
            self._dialog.path = selected_item.path
            self._dialog.position = self._get_category_index(selected_item) + 1
        else:
            if selected_item is not None:
                self._dialog.path = selected_item.path + "/"
            self._dialog.position = self._dialog.maximum_position
            self._dialog.signal_ok.connect(self._add_category)

        self._update_dialog_position_limits(self._dialog.path)
        logging.debug(f"Running CategoryDialog ({edit=})")
        self._dialog.exec()

    def _add_category(self) -> None:
        path = self._dialog.path
        type_ = CategoryType(self._dialog.type_)
        index = self._dialog.position - 1

        logging.info(f"Adding Category: {path=}, type={type_.name}, {index=}")
        try:
            self._record_keeper.add_category(path, type_, index)
        except Exception as exception:
            handle_exception(exception)
            return

        parent_category = self._get_parent_category_from_path(path)
        new_category = self._record_keeper.get_category(path)
        index_actual = self._get_category_index(new_category)

        self._dialog.close()
        stats = self._calculate_stats_after_change()
        if stats is None:
            return
        model = self._get_current_model()
        model.pre_add(parent_category, index_actual)
        self._load_stats(stats)
        model.post_add()
        self.event_data_changed()
        self._recalculate_data = False

    def _edit_category(self) -> None:
        model = self._get_current_model()
        item = model.get_selected_category()
        if item is None:
            raise ValueError("Cannot edit an unselected item.")
        previous_parent = item.parent
        previous_path = self._dialog.current_path
        previous_index = self._get_category_index(item)
        new_path = self._dialog.path
        new_parent = self._get_parent_category_from_path(new_path)
        new_index = self._dialog.position - 1

        logging.info(
            f"Editing Category at path='{item.path}', index={previous_index}: "
            f"new path='{new_path}', new index={new_index}"
        )
        try:
            self._record_keeper.edit_category(
                current_path=previous_path, new_path=new_path, index=new_index
            )
        except Exception as exception:
            handle_exception(exception)
            return

        edited_category = self._record_keeper.get_category(new_path)
        new_index_actual = self._get_category_index(edited_category)

        move = new_parent != previous_parent or new_index_actual != previous_index

        self._dialog.close()
        stats = self._calculate_stats_after_change()
        if stats is None:
            return
        if move:
            model.pre_move_item(
                previous_parent=previous_parent,
                previous_index=previous_index,
                new_parent=new_parent,
                new_index=new_index_actual,
            )
        self._load_stats(stats)
        if move:
            model.post_move_item()
        self._tree_selection_changed()
        self.event_data_changed()
        self._recalculate_data = False

    def _delete_category(self) -> None:
        model = self._get_current_model()
        item = model.get_selected_category()
        if item is None:
            raise ValueError("Cannot delete non-existent item.")

        logging.info(f"Removing Category at path='{item.path}'")
        try:
            self._record_keeper.remove_category(item.path)
        except Exception as exception:
            handle_exception(exception)
            return

        stats = self._calculate_stats_after_change()
        if stats is None:
            return
        model.pre_remove_item(item)
        self._load_stats(stats)
        model.post_remove_item()
        self.event_data_changed()
        self._recalculate_data = False

    def _initialize_signals(self) -> None:
        self._view.signal_tree_selection_changed.connect(self._tree_selection_changed)
        self._view.signal_tab_changed.connect(self._tree_selection_changed)
        self._view.signal_expand_all_below.connect(self._expand_all_below)
        self._view.signal_add.connect(lambda: self._run_dialog(edit=False))
        self._view.signal_edit.connect(lambda: self._run_dialog(edit=True))
        self._view.signal_delete.connect(self._delete_category)
        self._view.signal_show_transactions.connect(self._show_transactions)
        self._view.signal_income_search_text_changed.connect(
            self._filter_income_categories
        )
        self._view.signal_expense_search_text_changed.connect(
            self._filter_expense_categories
        )
        self._view.signal_dual_purpose_search_text_changed.connect(
            self._filter_dual_purpose_categories
        )

        self._tree_selection_changed()  # called to ensure context menu is OK at start

    def _tree_selection_changed(self) -> None:
        model = self._get_current_model()
        item = model.get_selected_category()
        transactions = model.get_selected_category_transactions()

        enable_modify_object = item is not None
        enable_add_objects = True
        enable_expand_below = isinstance(item, Category) and len(item.children) > 0
        enable_show_transactions = transactions is not None and len(transactions) > 0

        self._view.enable_actions(
            enable_add_objects=enable_add_objects,
            enable_modify_object=enable_modify_object,
            enable_show_transactions=enable_show_transactions,
            enable_expand_below=enable_expand_below,
        )

    def _filter_income_categories(self, pattern: str) -> None:
        if ("[" in pattern and "]" not in pattern) or "[]" in pattern:
            return
        self._proxy_income.setFilterWildcard(pattern)
        self._view.incomeTreeView.expandAll()

    def _filter_expense_categories(self, pattern: str) -> None:
        if ("[" in pattern and "]" not in pattern) or "[]" in pattern:
            return
        self._proxy_expense.setFilterWildcard(pattern)
        self._view.expenseTreeView.expandAll()

    def _filter_dual_purpose_categories(self, pattern: str) -> None:
        if ("[" in pattern and "]" not in pattern) or "[]" in pattern:
            return
        self._proxy_dual_purpose.setFilterWildcard(pattern)
        self._view.incomeAndExpenseTreeView.expandAll()

    def _initialize_models(self) -> None:
        self._proxy_income = QSortFilterProxyModel(self._view.incomeTreeView)
        self._model_income = CategoryTreeModel(
            tree_view=self._view.incomeTreeView,
            proxy=self._proxy_income,
        )
        self._proxy_income.setSourceModel(self._model_income)
        self._proxy_income.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self._proxy_income.setRecursiveFilteringEnabled(True)
        self._proxy_income.setSortRole(Qt.ItemDataRole.UserRole)
        self._proxy_income.setFilterRole(Qt.ItemDataRole.UserRole + 1)
        self._view.incomeTreeView.setModel(self._proxy_income)

        self._proxy_expense = QSortFilterProxyModel(self._view.expenseTreeView)
        self._model_expense = CategoryTreeModel(
            tree_view=self._view.expenseTreeView,
            proxy=self._proxy_expense,
        )
        self._proxy_expense.setSourceModel(self._model_expense)
        self._proxy_expense.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self._proxy_expense.setRecursiveFilteringEnabled(True)
        self._proxy_expense.setSortRole(Qt.ItemDataRole.UserRole)
        self._proxy_expense.setFilterRole(Qt.ItemDataRole.UserRole + 1)
        self._view.expenseTreeView.setModel(self._proxy_expense)

        self._proxy_dual_purpose = QSortFilterProxyModel(
            self._view.incomeAndExpenseTreeView
        )
        self._model_dual_purpose = CategoryTreeModel(
            tree_view=self._view.incomeAndExpenseTreeView,
            proxy=self._proxy_dual_purpose,
        )
        self._proxy_dual_purpose.setSourceModel(self._model_dual_purpose)
        self._proxy_dual_purpose.setFilterCaseSensitivity(
            Qt.CaseSensitivity.CaseInsensitive
        )
        self._proxy_dual_purpose.setRecursiveFilteringEnabled(True)
        self._proxy_dual_purpose.setSortRole(Qt.ItemDataRole.UserRole)
        self._proxy_dual_purpose.setFilterRole(Qt.ItemDataRole.UserRole + 1)
        self._view.incomeAndExpenseTreeView.setModel(self._proxy_dual_purpose)

    def _get_current_model(self) -> CategoryTreeModel:
        type_ = self._view.category_type
        if type_ == CategoryType.INCOME:
            return self._model_income
        if type_ == CategoryType.EXPENSE:
            return self._model_expense
        return self._model_dual_purpose

    def _update_dialog_position_limits(self, path: str) -> None:
        if self._dialog.edit:
            self._update_edit_dialog_position_limits(path)
        else:
            self._update_add_dialog_position_limits(path)

    def _update_add_dialog_position_limits(self, path: str) -> None:
        parent_path, _, _ = path.rpartition("/")

        if not parent_path:
            type_ = self._view.category_type
            root_categories = self._get_root_categories_for_type(type_)
            maximum_position = len(root_categories) + 1
        else:
            try:
                parent = self._record_keeper.get_category(parent_path)
                maximum_position = len(parent.children) + 1
            except NotFoundError:
                maximum_position = 1

        self._dialog.maximum_position = maximum_position

    def _update_edit_dialog_position_limits(self, path: str) -> None:
        current_path = self._dialog.current_path
        try:
            current_category = self._record_keeper.get_category(current_path)
        except NotFoundError:
            return
        parent_path, _, _ = path.rpartition("/")

        if not parent_path:
            type_ = self._view.category_type
            root_categories = self._get_root_categories_for_type(type_)
            maximum_position = len(root_categories)
            if current_category not in root_categories:
                maximum_position += 1
        else:
            try:
                parent = self._record_keeper.get_category(parent_path)
                maximum_position = len(parent.children)
                if current_category not in parent.children:
                    maximum_position += 1
            except NotFoundError:
                maximum_position = 1

        self._dialog.maximum_position = maximum_position

    def _get_flat_categories_for_type(
        self, type_: CategoryType
    ) -> tuple[Category, ...]:
        if type_ == CategoryType.INCOME:
            return self._record_keeper.income_categories
        if type_ == CategoryType.EXPENSE:
            return self._record_keeper.expense_categories
        return self._record_keeper.dual_purpose_categories

    def _get_root_categories_for_type(
        self, type_: CategoryType
    ) -> tuple[Category, ...]:
        if type_ == CategoryType.INCOME:
            return self._record_keeper.root_income_categories
        if type_ == CategoryType.EXPENSE:
            return self._record_keeper.root_expense_categories
        return self._record_keeper.root_dual_purpose_categories

    def _get_category_index(self, category: Category) -> int:
        if category.parent is not None:
            return category.parent.children.index(category)
        root_categories = self._get_root_categories_for_type(category.type_)
        return root_categories.index(category)

    def _get_parent_category_from_path(self, path: str) -> Category | None:
        if "/" not in path:
            return None
        parent_path, _, _ = path.rpartition("/")
        try:
            return self._record_keeper.get_category(parent_path)
        except NotFoundError:
            return None

    def _show_transactions(self) -> None:
        model = self._get_current_model()
        category = model.get_selected_category()
        transactions = model.get_selected_category_transactions()
        if category is None or transactions is None:
            return
        title = f"Category Transactions - {category.path}"
        self._transaction_table_form_presenter.event_data_changed.append(
            self._transaction_table_form_data_changed
        )
        self._transaction_table_form_presenter.event_form_closed.append(
            self._transaction_table_form_closed
        )
        self._transaction_table_form_presenter.show_data(
            transactions, title, self._view
        )

    def _transaction_table_form_data_changed(
        self,
        *_: Any,
        **__: Any,
    ) -> None:
        self._recalculate_data = True

    def _transaction_table_form_closed(self) -> None:
        if self._recalculate_data:
            self._reset_model()
        self._transaction_table_form_presenter.event_data_changed.remove(
            self._transaction_table_form_data_changed
        )
        self._transaction_table_form_presenter.event_form_closed.remove(
            self._transaction_table_form_closed
        )
