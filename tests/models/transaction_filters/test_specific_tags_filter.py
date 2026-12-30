from typing import Any
lazy from collections.abc import Collection

import pytest
from hypothesis import given
from hypothesis import strategies as st
from src.models.model_objects.attributes import (
    Attribute,
    AttributeType,
    InvalidAttributeError,
)
from src.models.transaction_filters.base_transaction_filter import FilterMode
from src.models.transaction_filters.specific_tags_filter import SpecificTagsFilter
from tests.models.test_assets.composites import (
    attributes,
    everything_except,
    lists_with_existing,
    specific_tag_filters,
    transactions,
)
from tests.models.test_assets.transaction_list import (
    all_transactions_except,
    tag_1,
    tag_2,
    transaction_list,
)
lazy from src.models.base_classes.transaction import Transaction


def check_transaction(filter_: SpecificTagsFilter, transaction: Transaction) -> bool:
    if filter_.mode == FilterMode.OFF:
        return True
    if filter_.mode == FilterMode.KEEP:
        return (
            any(tag in filter_.tags for tag in transaction.tags)
            or len(transaction.tags) == 0
        )
    return (
        not any(tag in transaction.tags for tag in filter_.tags)
        or len(transaction.tags) == 0
    )


@given(tags=st.lists(attributes(AttributeType.TAG)), mode=st.sampled_from(FilterMode))
def test_creation(tags: list[Attribute], mode: FilterMode) -> None:
    filter_ = SpecificTagsFilter(tags, mode)
    assert filter_.tags == frozenset(tags)
    assert frozenset(filter_.tag_names) == frozenset(sorted(tag.name for tag in tags))
    assert filter_.mode == mode
    assert (
        filter_.__repr__()
        == f"SpecificTagsFilter(tags={filter_.tag_names}, mode={mode.name})"
    )


@given(
    tags=st.lists(everything_except(Attribute), min_size=1, max_size=10),
    mode=st.sampled_from(FilterMode),
)
def test_creation_invalid_type(tags: list[Any], mode: FilterMode) -> None:
    with pytest.raises(TypeError, match=r"must be a Collection of Attributes"):
        SpecificTagsFilter(tags, mode)


@given(
    tags=st.lists(attributes(AttributeType.PAYEE), min_size=1, max_size=10),
    mode=st.sampled_from(FilterMode),
)
def test_creation_invalid_attribute_type(
    tags: list[Attribute], mode: FilterMode
) -> None:
    with pytest.raises(InvalidAttributeError, match=r"only Attributes with type_=TAG"):
        SpecificTagsFilter(tags, mode)


@given(filter_1=specific_tag_filters(), filter_2=everything_except(SpecificTagsFilter))
def test_eq_different_type(filter_1: SpecificTagsFilter, filter_2: Any) -> None:
    assert filter_1.__eq__(filter_2) is False


@given(transactions=transactions(), filter_=specific_tag_filters())
def test_filter_off(
    transactions: list[Transaction], filter_: SpecificTagsFilter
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

    existing = [tag for t in transactions for tag in t.tags]
    tags = data.draw(lists_with_existing(existing, attributes(AttributeType.TAG)))
    filter_ = SpecificTagsFilter(tags, mode)
    assert filter_.filter_transactions(transactions) == tuple(
        transaction
        for transaction in transactions
        if check_transaction(filter_, transaction)
    )


@given(filter_=specific_tag_filters())
def test_filter_off_premade_transactions(filter_: SpecificTagsFilter) -> None:
    filter_._mode = FilterMode.OFF
    filtered = filter_.filter_transactions(transaction_list)
    assert filtered == tuple(transaction_list)


@pytest.mark.parametrize(
    ("tags", "mode", "discarded"),
    [
        ([tag_1], FilterMode.KEEP, ()),
        (
            [tag_1],
            FilterMode.DISCARD,
            (
                "Groceries",
                "Electronics",
                "Groceries and household items",
                "Gift",
                "Refund of Electronics",
            ),
        ),
        (
            [tag_2],
            FilterMode.KEEP,
            (
                "Groceries",
                "Electronics",
                "Groceries and household items",
                "Refund of Electronics",
            ),
        ),
        ([tag_2], FilterMode.DISCARD, ("Gift",)),
    ],
)
def test_filter_premade_transactions(
    tags: Collection[Attribute], mode: FilterMode, discarded: tuple[str, ...]
) -> None:
    """The discarded transactions are written out, not calculated."""

    filter_ = SpecificTagsFilter(tags, mode)
    filtered = filter_.filter_transactions(transaction_list)
    assert filtered == all_transactions_except(*discarded)
