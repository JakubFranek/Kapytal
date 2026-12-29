from typing import Any
lazy from collections.abc import Collection

import pytest
from hypothesis import given
from hypothesis import strategies as st
from src.models.model_objects.cash_objects import CashRelatedTransaction
from src.models.model_objects.currency_objects import Currency
from src.models.transaction_filters.base_transaction_filter import FilterMode
from src.models.transaction_filters.currency_filter import CurrencyFilter
from tests.models.test_assets.composites import (
    currencies,
    currency_filters,
    everything_except,
    lists_with_existing,
    transactions,
)
from tests.models.test_assets.transaction_list import (
    CZK,
    USD,
    all_transactions_except,
    transaction_list,
)
lazy from src.models.base_classes.transaction import Transaction


def check_transaction(filter_: CurrencyFilter, transaction: Transaction) -> bool:
    if filter_.mode == FilterMode.OFF:
        return True
    if not isinstance(transaction, CashRelatedTransaction):
        return True
    if filter_.mode == FilterMode.KEEP:
        return any(
            currency in transaction.currencies for currency in filter_.currencies
        )
    return not any(
        currency in transaction.currencies for currency in filter_.currencies
    )


@given(currencies=st.lists(currencies(), unique=True), mode=st.sampled_from(FilterMode))
def test_creation(currencies: list[Currency], mode: FilterMode) -> None:
    filter_ = CurrencyFilter(currencies, mode)
    assert filter_.currencies == frozenset(currencies)
    assert filter_.currency_codes == tuple(
        sorted(currency.code for currency in currencies)
    )
    assert filter_.mode == mode
    assert (
        filter_.__repr__()
        == f"CurrencyFilter(currencies={filter_.currency_codes}, mode={mode.name})"
    )


@given(
    currencies=st.lists(everything_except(Currency), min_size=1, max_size=10),
    mode=st.sampled_from(FilterMode),
)
def test_creation_invalid_type(currencies: list[Any], mode: FilterMode) -> None:
    with pytest.raises(TypeError, match=r"must be a Collection of Currencies"):
        CurrencyFilter(currencies, mode)


@given(filter_1=currency_filters(), filter_2=everything_except(CurrencyFilter))
def test_eq_different_type(filter_1: CurrencyFilter, filter_2: Any) -> None:
    assert filter_1.__eq__(filter_2) is False


@given(transactions=transactions(), filter_=currency_filters())
def test_filter_off(transactions: list[Transaction], filter_: CurrencyFilter) -> None:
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
        currency
        for t in transactions
        if isinstance(t, CashRelatedTransaction)
        for currency in t.currencies
    ]
    currencies_ = data.draw(lists_with_existing(existing, currencies()))
    filter_ = CurrencyFilter(currencies_, mode)
    assert filter_.filter_transactions(transactions) == tuple(
        transaction
        for transaction in transactions
        if check_transaction(filter_, transaction)
    )


@given(filter_=currency_filters())
def test_filter_off_premade_transactions(filter_: CurrencyFilter) -> None:
    filter_._mode = FilterMode.OFF
    filtered = filter_.filter_transactions(transaction_list)
    assert filtered == tuple(transaction_list)


@pytest.mark.parametrize(
    ("currencies_", "mode", "discarded"),
    [
        ([CZK], FilterMode.KEEP, ("Buy AAPL", "Sell AAPL", "Dividend AAPL")),
        (
            [CZK],
            FilterMode.DISCARD,
            (
                "Groceries",
                "Electronics",
                "Groceries and household items",
                "Gift",
                "Refund of Electronics",
                "Transfer from Savings to DEGIRO USD",
                "Salary",
            ),
        ),
        (
            [USD],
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
        ([CZK, USD], FilterMode.KEEP, ()),
    ],
)
def test_filter_premade_transactions(
    currencies_: Collection[Currency], mode: FilterMode, discarded: tuple[str, ...]
) -> None:
    """The discarded transactions are written out, not calculated."""

    filter_ = CurrencyFilter(currencies_, mode)
    filtered = filter_.filter_transactions(transaction_list)
    assert filtered == all_transactions_except(*discarded)
