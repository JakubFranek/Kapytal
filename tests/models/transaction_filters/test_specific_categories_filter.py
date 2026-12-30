import unicodedata
from typing import Any
lazy from collections.abc import Collection

import pytest
from hypothesis import given
from hypothesis import strategies as st
from src.models.model_objects.attributes import Category, CategoryType
from src.models.model_objects.cash_objects import (
    CategorizedCashTransaction,
)
from src.models.transaction_filters.base_transaction_filter import FilterMode
from src.models.transaction_filters.specific_categories_filter import (
    SpecificCategoriesFilter,
)
from tests.models.test_assets.composites import (
    categories,
    everything_except,
    lists_with_existing,
    specific_categories_filters,
    transactions,
)
from tests.models.test_assets.transaction_list import (
    all_transactions_except,
    category_food,
    category_gift,
    category_household,
    category_salary,
    transaction_list,
)
lazy from src.models.base_classes.transaction import Transaction


def check_transaction(
    filter_: SpecificCategoriesFilter, transaction: Transaction
) -> bool:
    if filter_.mode == FilterMode.OFF:
        return True
    if not isinstance(transaction, CategorizedCashTransaction):
        return True
    if filter_.mode == FilterMode.KEEP:
        return any(
            category in filter_.categories for category in transaction.categories
        )
    return not any(
        category in filter_.categories for category in transaction.categories
    )


@given(categories=st.lists(categories()), mode=st.sampled_from(FilterMode))
def test_creation(categories: list[Category], mode: FilterMode) -> None:
    filter_ = SpecificCategoriesFilter(categories, mode)
    income_categories = frozenset(
        category for category in categories if category.type_ == CategoryType.INCOME
    )
    expense_categories = frozenset(
        category for category in categories if category.type_ == CategoryType.EXPENSE
    )
    dual_purpose_categories = frozenset(
        category
        for category in categories
        if category.type_ == CategoryType.DUAL_PURPOSE
    )
    assert filter_.categories == frozenset(categories)
    assert filter_.income_categories == income_categories
    assert filter_.expense_categories == expense_categories
    assert filter_.dual_purpose_categories == dual_purpose_categories
    # paths differing only in case have no defined order between them
    sort_keys = [
        unicodedata.normalize("NFD", path.lower()) for path in filter_.category_paths
    ]
    assert sort_keys == sorted(sort_keys)
    assert sorted(filter_.category_paths) == sorted(
        category.path for category in categories
    )
    assert filter_.mode == mode
    assert filter_.__repr__() == (
        f"SpecificCategoriesFilter(categories={filter_.category_paths}, "
        f"mode={mode.name})"
    )


@given(
    categories=st.lists(everything_except(Category), min_size=1, max_size=10),
    mode=st.sampled_from(FilterMode),
)
def test_creation_invalid_type(categories: list[Any], mode: FilterMode) -> None:
    with pytest.raises(TypeError, match=r"must be a Collection of Categories"):
        SpecificCategoriesFilter(categories, mode)


@given(
    filter_1=specific_categories_filters(),
    filter_2=everything_except(SpecificCategoriesFilter),
)
def test_eq_different_type(filter_1: SpecificCategoriesFilter, filter_2: Any) -> None:
    assert filter_1.__eq__(filter_2) is False


@given(transactions=transactions(), filter_=specific_categories_filters())
def test_filter_off(
    transactions: list[Transaction], filter_: SpecificCategoriesFilter
) -> None:
    filter_._mode = FilterMode.OFF
    filtered = filter_.filter_transactions(transactions)
    assert filtered == tuple(transactions)


@given(
    transactions=transactions(),
    mode=st.sampled_from((FilterMode.KEEP, FilterMode.DISCARD)),
    data=st.data(),
)
def test_filter_keep_and_discard(
    transactions: tuple[Transaction, ...], mode: FilterMode, data: st.DataObject
) -> None:
    """Members of the filter are drawn also from the transactions, so that some of
    them match."""

    existing = [
        category
        for t in transactions
        if isinstance(t, CategorizedCashTransaction)
        for category in t.categories
    ]
    categories_ = data.draw(lists_with_existing(existing, categories()))
    filter_ = SpecificCategoriesFilter(categories_, mode)
    assert filter_.filter_transactions(transactions) == tuple(
        transaction
        for transaction in transactions
        if check_transaction(filter_, transaction)
    )


@given(filter_=specific_categories_filters())
def test_filter_off_premade_transactions(filter_: SpecificCategoriesFilter) -> None:
    filter_._mode = FilterMode.OFF
    filtered = filter_.filter_transactions(transaction_list)
    assert filtered == tuple(transaction_list)


@pytest.mark.parametrize(
    ("categories_", "mode", "discarded"),
    [
        (
            [category_household],
            FilterMode.KEEP,
            ("Groceries", "Electronics", "Gift", "Refund of Electronics", "Salary"),
        ),
        ([category_household], FilterMode.DISCARD, ("Groceries and household items",)),
        (
            [category_food],
            FilterMode.DISCARD,
            (
                "Groceries",
                "Electronics",
                "Groceries and household items",
                "Refund of Electronics",
            ),
        ),
        (
            [category_gift, category_salary],
            FilterMode.KEEP,
            (
                "Groceries",
                "Electronics",
                "Groceries and household items",
                "Refund of Electronics",
            ),
        ),
    ],
)
def test_filter_premade_transactions(
    categories_: Collection[Category], mode: FilterMode, discarded: tuple[str, ...]
) -> None:
    """The discarded transactions are written out, not calculated."""

    filter_ = SpecificCategoriesFilter(categories_, mode)
    filtered = filter_.filter_transactions(transaction_list)
    assert filtered == all_transactions_except(*discarded)
