import logging

from PyQt6.QtCore import QSortFilterProxyModel, Qt
from src.models.transaction_filters.base_transaction_filter import FilterMode
from src.view_models.checkable_category_tree_model import CheckableCategoryTreeModel
lazy from src.models.model_objects.attributes import Category
lazy from src.models.record_keeper import RecordKeeper
lazy from src.models.transaction_filters.multiple_categories_filter import (
    MultipleCategoriesFilter,
)
lazy from src.models.transaction_filters.specific_categories_filter import (
    SpecificCategoriesFilter,
)
lazy from src.views.forms.transaction_filter_form import TransactionFilterForm


class CategoryFilterPresenter:
    def __init__(
        self, form: TransactionFilterForm, record_keeper: RecordKeeper
    ) -> None:
        self._form = form
        self._record_keeper = record_keeper
        self._initialize_models()
        self._connect_to_signals()

    @property
    def specific_categories_filter_mode(self) -> FilterMode:
        return self._form.specific_categories_filter_mode

    @property
    def multiple_categories_filter_mode(self) -> FilterMode:
        return self._form.multiple_categories_filter_mode

    @property
    def checked_categories(self) -> tuple[Category, ...]:
        return (
            self._income_categories_model.checked_categories
            + self._expense_categories_model.checked_categories
            + self._dual_purpose_categories_model.checked_categories
        )

    def load_record_keeper(self, record_keeper: RecordKeeper) -> None:
        self._record_keeper = record_keeper
        self._income_categories_model.pre_reset_model()
        self._expense_categories_model.pre_reset_model()
        self._dual_purpose_categories_model.pre_reset_model()
        self._income_categories_model.load_flat_categories(
            record_keeper.income_categories
        )
        self._expense_categories_model.load_flat_categories(
            record_keeper.expense_categories
        )
        self._dual_purpose_categories_model.load_flat_categories(
            record_keeper.dual_purpose_categories
        )
        self._income_categories_model.post_reset_model()
        self._expense_categories_model.post_reset_model()
        self._dual_purpose_categories_model.post_reset_model()

        self._update_checked_categories_number()

    def load_from_category_filters(
        self,
        specific_categories_filter: SpecificCategoriesFilter,
        multiple_categories_filter: MultipleCategoriesFilter,
    ) -> None:
        if specific_categories_filter.mode != FilterMode.OFF:
            self._income_categories_model.load_checked_categories(
                specific_categories_filter.income_categories
            )
            self._expense_categories_model.load_checked_categories(
                specific_categories_filter.expense_categories
            )
            self._dual_purpose_categories_model.load_checked_categories(
                specific_categories_filter.dual_purpose_categories
            )

        self._form.multiple_categories_filter_mode = multiple_categories_filter.mode
        self._form.specific_categories_filter_mode = specific_categories_filter.mode

        self._update_checked_categories_number()

    def _filter(self, pattern: str, proxy: QSortFilterProxyModel) -> None:
        if ("[" in pattern and "]" not in pattern) or "[]" in pattern:
            return
        if proxy == self._income_categories_proxy:
            proxy.setFilterWildcard(pattern)
            self._form.income_category_tree_view.expandAll()
        elif proxy == self._expense_categories_proxy:
            proxy.setFilterWildcard(pattern)
            self._form.expense_category_tree_view.expandAll()
        else:
            proxy.setFilterWildcard(pattern)
            self._form.dual_purpose_category_tree_view.expandAll()

    def _initialize_models(self) -> None:
        self._income_categories_proxy = QSortFilterProxyModel(self._form)
        self._expense_categories_proxy = QSortFilterProxyModel(self._form)
        self._dual_purpose_categories_proxy = QSortFilterProxyModel(self._form)

        self._income_categories_proxy.setFilterCaseSensitivity(
            Qt.CaseSensitivity.CaseInsensitive
        )
        self._expense_categories_proxy.setFilterCaseSensitivity(
            Qt.CaseSensitivity.CaseInsensitive
        )
        self._dual_purpose_categories_proxy.setFilterCaseSensitivity(
            Qt.CaseSensitivity.CaseInsensitive
        )

        self._income_categories_proxy.setFilterRole(Qt.ItemDataRole.UserRole)
        self._expense_categories_proxy.setFilterRole(Qt.ItemDataRole.UserRole)
        self._dual_purpose_categories_proxy.setFilterRole(Qt.ItemDataRole.UserRole)

        self._income_categories_proxy.setRecursiveFilteringEnabled(True)
        self._expense_categories_proxy.setRecursiveFilteringEnabled(True)
        self._dual_purpose_categories_proxy.setRecursiveFilteringEnabled(True)

        self._income_categories_model = CheckableCategoryTreeModel()
        self._expense_categories_model = CheckableCategoryTreeModel()
        self._dual_purpose_categories_model = CheckableCategoryTreeModel()

        self._income_categories_proxy.setSourceModel(self._income_categories_model)
        self._expense_categories_proxy.setSourceModel(self._expense_categories_model)
        self._dual_purpose_categories_proxy.setSourceModel(
            self._dual_purpose_categories_model
        )

        self._form.income_category_tree_view.setModel(self._income_categories_proxy)
        self._form.expense_category_tree_view.setModel(self._expense_categories_proxy)
        self._form.dual_purpose_category_tree_view.setModel(
            self._dual_purpose_categories_proxy
        )

        self._income_categories_model.event_checked_categories_changed.append(
            self._update_checked_categories_number
        )
        self._expense_categories_model.event_checked_categories_changed.append(
            self._update_checked_categories_number
        )
        self._dual_purpose_categories_model.event_checked_categories_changed.append(
            self._update_checked_categories_number
        )

    def _connect_to_signals(self) -> None:
        self._form.signal_category_selection_mode_changed.connect(
            self._selection_mode_changed
        )
        self._form.signal_categories_update_number_selected.connect(
            self._update_checked_categories_number
        )

        self._form.signal_income_categories_select_all.connect(
            self._income_categories_model.select_all
        )
        self._form.signal_income_categories_unselect_all.connect(
            self._income_categories_model.unselect_all
        )
        self._form.signal_expense_categories_select_all.connect(
            self._expense_categories_model.select_all
        )
        self._form.signal_expense_categories_unselect_all.connect(
            self._expense_categories_model.unselect_all
        )
        self._form.signal_dual_purpose_categories_select_all.connect(
            self._dual_purpose_categories_model.select_all
        )
        self._form.signal_dual_purpose_categories_unselect_all.connect(
            self._dual_purpose_categories_model.unselect_all
        )

        self._form.signal_income_categories_search_text_changed.connect(
            lambda pattern: self._filter(pattern, self._income_categories_proxy)
        )
        self._form.signal_expense_categories_search_text_changed.connect(
            lambda pattern: self._filter(pattern, self._expense_categories_proxy)
        )
        self._form.signal_dual_purpose_categories_search_text_changed.connect(
            lambda pattern: self._filter(pattern, self._dual_purpose_categories_proxy)
        )

    def _selection_mode_changed(self) -> None:
        selection_mode = self._form.category_selection_mode
        self._income_categories_model.set_selection_mode(selection_mode)
        self._expense_categories_model.set_selection_mode(selection_mode)
        self._dual_purpose_categories_model.set_selection_mode(selection_mode)
        logging.debug(f"Category selection mode changed: {selection_mode.name}")

    def _update_checked_categories_number(self) -> None:
        income = len(self._income_categories_model.checked_categories)
        expense = len(self._expense_categories_model.checked_categories)
        dual_purpose = len(self._dual_purpose_categories_model.checked_categories)

        income_total = len(self._record_keeper.income_categories)
        expense_total = len(self._record_keeper.expense_categories)
        dual_purpose_total = len(self._record_keeper.dual_purpose_categories)
        self._form.set_selected_category_numbers(
            income,
            income_total,
            expense,
            expense_total,
            dual_purpose,
            dual_purpose_total,
        )
