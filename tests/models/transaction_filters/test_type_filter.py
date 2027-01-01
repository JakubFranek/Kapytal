from enum import Enum
from typing import Any
lazy from collections.abc import Collection

import pytest
from hypothesis import given
from hypothesis import strategies as st
from src.models.base_classes.transaction import Transaction
from src.models.model_objects.cash_objects import (
    CashTransaction,
    CashTransactionType,
    CashTransfer,
    RefundTransaction,
)
from src.models.model_objects.security_objects import (
    SecurityTransaction,
    SecurityTransactionType,
    SecurityTransfer,
)
from src.models.transaction_filters.base_transaction_filter import FilterMode
from src.models.transaction_filters.transaction_filter import TransactionFilter
from src.models.transaction_filters.type_filter import TYPE_NAME_DICT, TypeFilter
from tests.models.test_assets.composites import (
    everything_except,
    transactions,
    type_filters,
)
from tests.models.test_assets.transaction_list import (
    all_transactions_except,
    transaction_list,
)

valid_types = (
    CashTransactionType.INCOME,
    CashTransactionType.EXPENSE,
    RefundTransaction,
    CashTransfer,
    SecurityTransfer,
    SecurityTransactionType.BUY,
    SecurityTransactionType.SELL,
    SecurityTransactionType.DIVIDEND,
)


def check_transaction(filter_: TypeFilter, transaction: Transaction) -> bool:
    if isinstance(transaction, CashTransaction | SecurityTransaction):
        return transaction.type_ in filter_.enum_types
    return isinstance(transaction, tuple(filter_.transaction_types))


@given(
    filter_mode=st.sampled_from(FilterMode),
    types=st.lists(
        st.sampled_from(valid_types),
        min_size=0,
        unique=True,
    ),
)
def test_creation(
    filter_mode: FilterMode,
    types: list[type[Transaction] | CashTransactionType | SecurityTransactionType],
) -> None:
    filter_ = TypeFilter(types, filter_mode)

    type_names = []
    for type_ in types:
        if isinstance(type_, Enum):
            type_names.append(type_.name)
        else:
            type_names.append(type_.__name__)

    assert filter_.mode == filter_mode
    assert filter_.types == frozenset(types)
    assert frozenset(filter_.type_names) == frozenset(
        TYPE_NAME_DICT[type_] for type_ in types
    )
    assert frozenset(filter_.transaction_types) == frozenset(
        type_ for type_ in types if isinstance(type_, type(Transaction))
    )
    assert frozenset(filter_.enum_types) == frozenset(
        type_
        for type_ in types
        if isinstance(type_, CashTransactionType | SecurityTransactionType)
    )
    assert filter_.__repr__() == (
        f"TypeFilter(types={filter_.type_names}, mode={filter_.mode.name})"
    )


@given(
    types=st.lists(
        everything_except(
            (type(Transaction), CashTransactionType, SecurityTransactionType)
        ),
        min_size=1,
    )
)
def test_invalid_types(types: Any) -> None:
    with pytest.raises(
        TypeError,
        match=r"Transaction types, CashTransactionType or SecurityTransactionType.",
    ):
        TypeFilter(types, FilterMode.OFF)


@given(
    filter_1=type_filters(),
    filter_2=everything_except(TypeFilter),
)
def test_eq_different_type(filter_1: TypeFilter, filter_2: Any) -> None:
    assert filter_1.__eq__(filter_2) is False


@given(
    transactions=transactions(),
    filter_=type_filters(),
)
def test_filter_off(transactions: list[Transaction], filter_: TypeFilter) -> None:
    filter_._mode = FilterMode.OFF
    filtered = filter_.filter_transactions(transactions)
    assert filtered == tuple(transactions)


@given(
    transactions=transactions(),
    filter_=type_filters(),
)
def test_filter_keep(transactions: list[Transaction], filter_: TypeFilter) -> None:
    filter_._mode = FilterMode.KEEP
    filtered = filter_.filter_transactions(transactions)
    assert filtered == tuple(
        transaction
        for transaction in transactions
        if check_transaction(filter_, transaction)
    )


@given(
    transactions=transactions(),
    filter_=type_filters(),
)
def test_filter_discard(transactions: list[Transaction], filter_: TypeFilter) -> None:
    filter_._mode = FilterMode.DISCARD
    filtered = filter_.filter_transactions(transactions)
    assert filtered == tuple(
        transaction
        for transaction in transactions
        if not check_transaction(filter_, transaction)
    )


@given(filter_=type_filters())
def test_filter_off_premade_transactions(filter_: TypeFilter) -> None:
    filter_._mode = FilterMode.OFF
    filtered = filter_.filter_transactions(transaction_list)
    assert filtered == tuple(transaction_list)


@pytest.mark.parametrize(
    ("types", "mode", "discarded"),
    [
        ([CashTransactionType.INCOME], FilterMode.DISCARD, ("Salary",)),
        (
            [CashTransactionType.EXPENSE],
            FilterMode.DISCARD,
            ("Groceries", "Electronics", "Groceries and household items", "Gift"),
        ),
        ([RefundTransaction], FilterMode.DISCARD, ("Refund of Electronics",)),
        ([CashTransfer], FilterMode.DISCARD, ("Transfer from Savings to DEGIRO USD",)),
        ([SecurityTransactionType.BUY], FilterMode.DISCARD, ("Buy AAPL",)),
        ([SecurityTransactionType.SELL], FilterMode.DISCARD, ("Sell AAPL",)),
        ([SecurityTransactionType.DIVIDEND], FilterMode.DISCARD, ("Dividend AAPL",)),
        ([SecurityTransfer], FilterMode.DISCARD, ("Transfer AAPL",)),
        (
            [SecurityTransactionType.DIVIDEND, SecurityTransfer],
            FilterMode.KEEP,
            (
                "Groceries",
                "Electronics",
                "Groceries and household items",
                "Gift",
                "Refund of Electronics",
                "Transfer from Savings to DEGIRO USD",
                "Buy AAPL",
                "Sell AAPL",
                "Salary",
            ),
        ),
        (valid_types, FilterMode.KEEP, ()),
    ],
)
def test_filter_premade_transactions(
    types: Collection[
        type[Transaction] | CashTransactionType | SecurityTransactionType
    ],
    mode: FilterMode,
    discarded: tuple[str, ...],
) -> None:
    """The discarded transactions are written out, not calculated."""

    filter_ = TypeFilter(types, mode)
    filtered = filter_.filter_transactions(transaction_list)
    assert filtered == all_transactions_except(*discarded)


def test_filter_discard_premade_transactions_all_types() -> None:
    filter_ = TypeFilter(valid_types, FilterMode.DISCARD)
    assert filter_.filter_transactions(transaction_list) == ()


def test_filter_type_names_custom() -> None:
    filter_ = TypeFilter(valid_types, FilterMode.KEEP)

    type_names = []
    for type_ in valid_types:
        if isinstance(type_, Enum):
            type_names.append(type_.name)
        else:
            type_names.append(type_.__name__)

    assert filter_.type_names == tuple(TYPE_NAME_DICT[type_] for type_ in filter_.types)


def test_discard_all_types() -> None:
    """A filter which discards all types does not let everything through."""

    filter_ = TypeFilter(valid_types, FilterMode.DISCARD)
    assert not filter_.is_all_pass
    assert TypeFilter(valid_types, FilterMode.KEEP).is_all_pass

    transaction_filter = TransactionFilter()
    transaction_filter.set_type_filter(valid_types, FilterMode.DISCARD)
    assert transaction_filter.filter_transactions(transaction_list) == ()
