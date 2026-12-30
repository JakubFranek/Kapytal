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
from src.models.model_objects.cash_objects import (
    CategorizedCashTransaction,
)
from src.models.transaction_filters.base_transaction_filter import FilterMode
from src.models.transaction_filters.payee_filter import PayeeFilter
from tests.models.test_assets.composites import (
    attributes,
    everything_except,
    lists_with_existing,
    payee_filters,
    transactions,
)
from tests.models.test_assets.transaction_list import (
    all_transactions_except,
    payee_alza,
    payee_tesco,
    transaction_list,
)
lazy from src.models.base_classes.transaction import Transaction


def check_transaction(filter_: PayeeFilter, transaction: Transaction) -> bool:
    if filter_.mode == FilterMode.OFF:
        return True
    if not isinstance(transaction, CategorizedCashTransaction):
        return True
    if filter_.mode == FilterMode.KEEP:
        return transaction.payee in filter_.payees
    return transaction.payee not in filter_.payees


@given(
    payees=st.lists(attributes(AttributeType.PAYEE)), mode=st.sampled_from(FilterMode)
)
def test_creation(payees: list[Attribute], mode: FilterMode) -> None:
    filter_ = PayeeFilter(payees, mode)
    assert filter_.payees == frozenset(payees)
    assert filter_.payee_names == frozenset(payee.name for payee in payees)
    assert filter_.mode == mode
    assert (
        filter_.__repr__()
        == f"PayeeFilter(payees={filter_.payee_names}, mode={mode.name})"
    )


@given(
    payees=st.lists(everything_except(Attribute), min_size=1, max_size=10),
    mode=st.sampled_from(FilterMode),
)
def test_creation_invalid_type(payees: list[Any], mode: FilterMode) -> None:
    with pytest.raises(TypeError, match=r"must be a Collection of Attributes"):
        PayeeFilter(payees, mode)


@given(
    payees=st.lists(attributes(AttributeType.TAG), min_size=1, max_size=10),
    mode=st.sampled_from(FilterMode),
)
def test_creation_invalid_attribute_type(
    payees: list[Attribute], mode: FilterMode
) -> None:
    with pytest.raises(
        InvalidAttributeError, match=r"only Attributes with type_=PAYEE"
    ):
        PayeeFilter(payees, mode)


@given(filter_1=payee_filters(), filter_2=everything_except(PayeeFilter))
def test_eq_different_type(filter_1: PayeeFilter, filter_2: Any) -> None:
    assert filter_1.__eq__(filter_2) is False


@given(transactions=transactions(), filter_=payee_filters())
def test_filter_off(transactions: list[Transaction], filter_: PayeeFilter) -> None:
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
        t.payee for t in transactions if isinstance(t, CategorizedCashTransaction)
    ]
    payees = data.draw(lists_with_existing(existing, attributes(AttributeType.PAYEE)))
    filter_ = PayeeFilter(payees, mode)
    assert filter_.filter_transactions(transactions) == tuple(
        transaction
        for transaction in transactions
        if check_transaction(filter_, transaction)
    )


@given(filter_=payee_filters())
def test_filter_off_premade_transactions(filter_: PayeeFilter) -> None:
    filter_._mode = FilterMode.OFF
    filtered = filter_.filter_transactions(transaction_list)
    assert filtered == tuple(transaction_list)


@pytest.mark.parametrize(
    ("payees", "mode", "discarded"),
    [
        (
            [payee_tesco],
            FilterMode.KEEP,
            ("Electronics", "Refund of Electronics", "Salary"),
        ),
        (
            [payee_tesco],
            FilterMode.DISCARD,
            ("Groceries", "Groceries and household items", "Gift"),
        ),
        ([payee_tesco, payee_alza], FilterMode.KEEP, ("Salary",)),
        (
            [],
            FilterMode.KEEP,
            (
                "Groceries",
                "Electronics",
                "Groceries and household items",
                "Gift",
                "Refund of Electronics",
                "Salary",
            ),
        ),
        ([], FilterMode.DISCARD, ()),
    ],
)
def test_filter_premade_transactions(
    payees: Collection[Attribute], mode: FilterMode, discarded: tuple[str, ...]
) -> None:
    """The discarded transactions are written out, not calculated."""

    filter_ = PayeeFilter(payees, mode)
    filtered = filter_.filter_transactions(transaction_list)
    assert filtered == all_transactions_except(*discarded)
