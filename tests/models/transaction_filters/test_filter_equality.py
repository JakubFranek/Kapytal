"""Equality and hashes of all filters, except for TransactionFilter."""

from collections.abc import Callable
from typing import Any

import pytest
from src.models.model_objects.currency_objects import CashAmount
from src.models.transaction_filters.account_filter import AccountFilter
from src.models.transaction_filters.base_transaction_filter import (
    BaseTransactionFilter,
    FilterMode,
)
from src.models.transaction_filters.cash_amount_filter import CashAmountFilter
from src.models.transaction_filters.currency_filter import CurrencyFilter
from src.models.transaction_filters.datetime_filter import DatetimeFilter
from src.models.transaction_filters.description_filter import DescriptionFilter
from src.models.transaction_filters.multiple_categories_filter import (
    MultipleCategoriesFilter,
)
from src.models.transaction_filters.payee_filter import PayeeFilter
from src.models.transaction_filters.security_filter import SecurityFilter
from src.models.transaction_filters.specific_categories_filter import (
    SpecificCategoriesFilter,
)
from src.models.transaction_filters.specific_tags_filter import SpecificTagsFilter
from src.models.transaction_filters.split_tags_filter import SplitTagsFilter
from src.models.transaction_filters.tagless_filter import TaglessFilter
from src.models.transaction_filters.type_filter import TypeFilter
from src.models.transaction_filters.uuid_filter import UUIDFilter
from tests.models.test_assets.transaction_list import (
    CZK,
    USD,
    cash_account_1,
    category_food,
    category_gift,
    earliest_datetime,
    latest_datetime,
    payee_alza,
    payee_tesco,
    security,
    security_account_1,
    tag_1,
    tag_2,
    transaction_list,
)
from tests.models.transaction_filters.test_type_filter import valid_types

CreateFilter = Callable[..., BaseTransactionFilter]
Members = tuple[Any, ...]

uuids = [transaction.uuid for transaction in transaction_list]

parametrize_filters = pytest.mark.parametrize(
    ("filter_type", "members", "same_members", "other_members"),
    [
        (
            AccountFilter,
            ([cash_account_1, security_account_1],),
            ([security_account_1, cash_account_1],),
            ([cash_account_1],),
        ),
        (
            CashAmountFilter,
            (CashAmount(1, CZK), CashAmount(2, CZK)),
            (CashAmount("1.00", CZK), CashAmount("2.00", CZK)),
            (CashAmount(1, CZK), CashAmount(3, CZK)),
        ),
        (CurrencyFilter, ([CZK, USD],), ([USD, CZK],), ([CZK],)),
        (
            DatetimeFilter,
            (earliest_datetime, latest_datetime),
            (earliest_datetime, latest_datetime),
            (earliest_datetime, earliest_datetime),
        ),
        (DescriptionFilter, ("text",), ("text",), ("other text",)),
        (
            PayeeFilter,
            ([payee_alza, payee_tesco],),
            ([payee_tesco, payee_alza],),
            ([payee_alza],),
        ),
        (SecurityFilter, ([security],), ([security, security],), ([],)),
        (
            SpecificCategoriesFilter,
            ([category_food, category_gift],),
            ([category_gift, category_food],),
            ([category_food],),
        ),
        (SpecificTagsFilter, ([tag_1, tag_2],), ([tag_2, tag_1],), ([tag_1],)),
        (TypeFilter, (valid_types,), (valid_types[::-1],), (valid_types[1:],)),
        (UUIDFilter, (uuids,), (uuids[::-1],), (uuids[1:],)),
    ],
)


@parametrize_filters
@pytest.mark.parametrize("mode", [FilterMode.KEEP, FilterMode.DISCARD])
def test_eq_hash(
    filter_type: CreateFilter,
    members: Members,
    same_members: Members,
    other_members: Members,
    mode: FilterMode,
) -> None:
    """Filters which are on are equal if their members and modes are equal."""

    filter_ = filter_type(*members, mode)
    assert filter_ == filter_type(*same_members, mode)
    assert hash(filter_) == hash(filter_type(*same_members, mode))
    assert filter_ != filter_type(*other_members, mode)
    for other_mode in set(FilterMode) - {mode}:
        assert filter_ != filter_type(*members, other_mode)


@parametrize_filters
def test_eq_off(
    filter_type: CreateFilter,
    members: Members,
    same_members: Members,
    other_members: Members,
) -> None:
    """Filters which are off are equal regardless of their members."""

    filter_ = filter_type(*members, FilterMode.OFF)
    assert filter_ == filter_type(*same_members, FilterMode.OFF)
    assert filter_ == filter_type(*other_members, FilterMode.OFF)


def test_hash_off() -> None:
    """Equal filters must have equal hashes."""

    filter_1 = PayeeFilter([payee_alza], FilterMode.OFF)
    filter_2 = PayeeFilter([payee_tesco], FilterMode.OFF)
    assert hash(filter_1) == hash(filter_2)

    amount = CashAmount(1, CZK)
    amount_filter_1 = CashAmountFilter(amount, amount, FilterMode.OFF)
    amount_filter_2 = CashAmountFilter(None, None, FilterMode.OFF)
    assert amount_filter_1 == amount_filter_2
    assert hash(amount_filter_1) == hash(amount_filter_2)


@pytest.mark.parametrize(
    "filter_type", [MultipleCategoriesFilter, SplitTagsFilter, TaglessFilter]
)
def test_eq_hash_without_members(filter_type: CreateFilter) -> None:
    """Filters without members are equal if their modes are equal."""

    for mode in FilterMode:
        assert filter_type(mode) == filter_type(mode)
        assert hash(filter_type(mode)) == hash(filter_type(mode))
        for other_mode in set(FilterMode) - {mode}:
            assert filter_type(mode) != filter_type(other_mode)
