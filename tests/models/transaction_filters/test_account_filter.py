from typing import Any
lazy from collections.abc import Collection

import pytest
from hypothesis import given
from hypothesis import strategies as st
from src.models.base_classes.account import Account
from src.models.model_objects.cash_objects import (
    CashTransfer,
    CategorizedCashTransaction,
)
from src.models.model_objects.security_objects import (
    SecurityTransaction,
    SecurityTransfer,
)
from src.models.transaction_filters.account_filter import AccountFilter
from src.models.transaction_filters.base_transaction_filter import FilterMode
from tests.models.test_assets.composites import (
    account_filters,
    cash_accounts,
    everything_except,
    lists_with_existing,
    security_accounts,
    transactions,
)
from tests.models.test_assets.transaction_list import (
    all_transactions_except,
    cash_account_1,
    cash_account_3,
    security_account_1,
    security_account_2,
    transaction_list,
)
lazy from src.models.base_classes.transaction import Transaction


def check_transaction(filter_: AccountFilter, transaction: Transaction) -> bool:
    if filter_.mode == FilterMode.OFF:
        return True
    return transaction.is_accounts_related(filter_.accounts)


def get_accounts(transaction: Transaction) -> tuple[Account, ...]:
    if isinstance(transaction, CashTransfer | SecurityTransfer):
        return (transaction.sender, transaction.recipient)
    if isinstance(transaction, SecurityTransaction):
        return (transaction.cash_account, transaction.security_account)
    if isinstance(transaction, CategorizedCashTransaction):
        return (transaction.account,)
    raise TypeError(f"Unexpected type: {type(transaction)}")


@given(
    accounts=st.lists(
        st.one_of(cash_accounts(), security_accounts()), min_size=0, max_size=10
    ),
    mode=st.sampled_from(FilterMode),
)
def test_creation(accounts: list[Account], mode: FilterMode) -> None:
    filter_ = AccountFilter(accounts, mode)
    assert filter_.accounts == tuple(accounts)
    assert filter_.accounts_set == frozenset(accounts)
    assert filter_.mode == mode
    assert (
        filter_.__repr__()
        == f"AccountFilter(accounts={tuple(accounts)}, mode={mode.name})"
    )


@given(
    accounts=st.lists(everything_except(Account), min_size=1, max_size=10),
    mode=st.sampled_from(FilterMode),
)
def test_creation_invalid_type(accounts: list[Account], mode: FilterMode) -> None:
    with pytest.raises(TypeError, match=r"must be a Collection of Accounts"):
        AccountFilter(accounts, mode)


@given(filter_1=account_filters(), filter_2=everything_except(AccountFilter))
def test_eq_different_type(filter_1: AccountFilter, filter_2: Any) -> None:
    assert filter_1.__eq__(filter_2) is False


@given(transactions=transactions(), filter_=account_filters())
def test_filter_off(transactions: list[Transaction], filter_: AccountFilter) -> None:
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

    existing = [account for t in transactions for account in get_accounts(t)]
    accounts = data.draw(
        lists_with_existing(existing, cash_accounts() | security_accounts())
    )
    filter_ = AccountFilter(accounts, mode)
    assert filter_.filter_transactions(transactions) == tuple(
        transaction
        for transaction in transactions
        if check_transaction(filter_, transaction) == (mode == FilterMode.KEEP)
    )


@given(filter_=account_filters())
def test_filter_off_premade_transactions(filter_: AccountFilter) -> None:
    filter_._mode = FilterMode.OFF
    filtered = filter_.filter_transactions(transaction_list)
    assert filtered == tuple(transaction_list)


@pytest.mark.parametrize(
    ("accounts", "mode", "discarded"),
    [
        (
            [cash_account_3],
            FilterMode.KEEP,
            (
                "Groceries",
                "Electronics",
                "Groceries and household items",
                "Gift",
                "Refund of Electronics",
                "Transfer AAPL",
                "Salary",
            ),
        ),
        (
            [cash_account_3],
            FilterMode.DISCARD,
            (
                "Transfer from Savings to DEGIRO USD",
                "Buy AAPL",
                "Sell AAPL",
                "Dividend AAPL",
            ),
        ),
        (
            [security_account_1],
            FilterMode.DISCARD,
            ("Buy AAPL", "Sell AAPL", "Transfer AAPL", "Dividend AAPL"),
        ),
        ([security_account_2], FilterMode.DISCARD, ("Transfer AAPL",)),
        (
            [cash_account_1, security_account_1],
            FilterMode.KEEP,
            ("Transfer from Savings to DEGIRO USD",),
        ),
    ],
)
def test_filter_premade_transactions(
    accounts: Collection[Account], mode: FilterMode, discarded: tuple[str, ...]
) -> None:
    """The discarded transactions are written out, not calculated."""

    filter_ = AccountFilter(accounts, mode)
    filtered = filter_.filter_transactions(transaction_list)
    assert filtered == all_transactions_except(*discarded)
