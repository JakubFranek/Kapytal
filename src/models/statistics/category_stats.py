from dataclasses import dataclass, field
from datetime import timedelta
lazy from collections.abc import Collection, Mapping, Sequence

from src.models.model_objects.cash_objects import (
    CashTransaction,
    CashTransactionType,
    CategorizedCashTransaction,
)
from src.models.statistics.common_classes import TransactionBalance
lazy from src.models.model_objects.attributes import Category
lazy from src.models.model_objects.currency_objects import CashAmount, Currency

type CategoryBalance = TransactionBalance[CategorizedCashTransaction]


@dataclass
class CategoryStats:
    category: Category
    transactions_self: int
    transactions_total: int
    # None if there is no base currency. The Category form can still be opened then,
    # for example to edit a category template, which contains no currency.
    balance: CashAmount | None
    transactions: set[CategorizedCashTransaction] = field(default_factory=set)

    @property
    def known_balance(self) -> CashAmount:
        """Balance for callers which require a base currency."""
        if self.balance is None:
            raise ValueError("There is no balance without a base Currency.")
        return self.balance

    def update_transaction_counts(self) -> None:
        """Updates transactions_self and transactions_total based on the current
        transactions set."""
        self.transactions_self = sum(
            1
            for transaction in self.transactions
            if self.category in transaction.categories
        )
        self.transactions_total = len(self.transactions)


# TODO: add all-encompassing class which would store all stats, averages,
# totals etc. and would cleanly interface with the view model


def calculate_periodic_totals_and_averages(
    periodic_stats: Mapping[str, Sequence[CategoryStats]], currency: Currency
) -> tuple[
    dict[str, CategoryBalance],
    dict[str, CategoryBalance],
    dict[str, CategoryBalance],
    dict[Category, CategoryBalance],
    dict[Category, CategoryBalance],
]:
    """Returns a tuple of (period_totals, period_income_totals, period_expense_totals,
    category_averages, category_totals)"""

    period_totals: dict[str, CategoryBalance] = {}
    period_income_totals: dict[str, CategoryBalance] = {}
    period_expense_totals: dict[str, CategoryBalance] = {}
    category_averages: dict[Category, CategoryBalance] = {}
    category_totals: dict[Category, CategoryBalance] = {
        stat.category: TransactionBalance(currency.zero_amount)
        for stats in periodic_stats.values()
        for stat in stats
    }

    for period, stats in periodic_stats.items():
        income_balance: CategoryBalance = TransactionBalance(currency.zero_amount)
        expense_balance: CategoryBalance = TransactionBalance(currency.zero_amount)
        total_balance: CategoryBalance = TransactionBalance(currency.zero_amount)

        for stat in stats:
            total_balance.transactions = total_balance.transactions.union(
                stat.transactions
            )

            if stat.category.parent is None:
                total_balance.balance += stat.balance
                income_data: CategoryBalance = TransactionBalance(currency.zero_amount)
                expense_data: CategoryBalance = TransactionBalance(currency.zero_amount)

                for transaction in stat.transactions:
                    date_ = transaction.date_
                    amount = transaction.get_amount_for_category(
                        stat.category, total=True
                    ).convert(currency, date_)
                    if (
                        isinstance(transaction, CashTransaction)
                        and transaction.type_ == CashTransactionType.INCOME
                    ):
                        income_data.add_transaction_balance({transaction}, amount)
                    else:
                        expense_data.add_transaction_balance({transaction}, amount)

                income_balance += income_data
                expense_balance += expense_data

            category_totals[stat.category].add_transaction_balance(
                stat.transactions, stat.known_balance
            )

        period_income_totals[period] = income_balance
        period_expense_totals[period] = expense_balance
        period_totals[period] = total_balance

    category_averages = {
        category: TransactionBalance(
            category_totals[category].balance / len(periodic_stats),
            category_totals[category].transactions,
        )
        for category in category_totals
    }
    return (
        period_totals,
        period_income_totals,
        period_expense_totals,
        category_averages,
        category_totals,
    )


def calculate_periodic_category_stats(
    transactions: Collection[CategorizedCashTransaction],
    base_currency: Currency,
    all_categories: Collection[Category],
    period_format: str = "%B %Y",
) -> dict[str, tuple[CategoryStats, ...]]:
    transactions = sorted(transactions, key=lambda x: x.chronological_key)

    start_date = transactions[0].datetime_
    end_date = transactions[-1].datetime_

    transactions_by_period: dict[str, list[CategorizedCashTransaction]] = {}

    # Generate all period keys (example: daily periods)
    current_date = start_date
    while current_date <= end_date:
        key = current_date.strftime(period_format)
        transactions_by_period[key] = []
        current_date += timedelta(days=1)
    transactions_by_period[end_date.strftime(period_format)] = []

    # separate transactions into bins by period
    for transaction in transactions:
        key = transaction.datetime_.strftime(period_format)
        transactions_by_period[key].append(transaction)

    stats_dict: dict[str, tuple[CategoryStats, ...]] = {}
    for period, transactions in transactions_by_period.items():
        period_stats = calculate_category_stats(
            transactions, base_currency, all_categories
        )
        stats_dict[period] = tuple(period_stats.values())

    return stats_dict


def calculate_category_stats(
    transactions: Collection[CategorizedCashTransaction],
    base_currency: Currency | None,
    categories: Collection[Category],
) -> dict[Category, CategoryStats]:
    stats_dict: dict[Category, CategoryStats] = {}
    for category in categories:
        stats = CategoryStats(
            category, 0, 0, base_currency.zero_amount if base_currency else None
        )
        stats_dict[category] = stats

    if base_currency is None:
        return stats_dict  # no base Currency means no Transactions

    for transaction in transactions:
        already_counted_ancestors = set()
        date_ = transaction.date_
        for category in transaction.categories:
            _amount = transaction.get_amount_for_category(category, total=True)
            if _amount.value_normalized == 0:
                continue

            stats = stats_dict[category]
            stats.transactions.add(transaction)

            stats.balance += _amount.convert(base_currency, date_)
            stats.transactions_self += 1
            stats.transactions_total += 1

            ancestors = category.ancestors
            for ancestor in ancestors:
                ancestor_stats = stats_dict[ancestor]
                ancestor_stats.transactions.add(transaction)
                if (
                    ancestor not in transaction.categories
                    and ancestor not in already_counted_ancestors
                ):
                    ancestor_stats.transactions_total += 1
                    ancestor_stats.balance += transaction.get_amount_for_category(
                        ancestor, total=True
                    ).convert(base_currency, date_)
                    already_counted_ancestors.add(ancestor)

    return stats_dict
