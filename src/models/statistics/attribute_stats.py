from collections import defaultdict
from dataclasses import dataclass, field
from datetime import timedelta
lazy from collections.abc import Collection, Mapping, Sequence
lazy from collections.abc import Set as AbstractSet

from src.models.model_objects.attributes import Attribute, AttributeType
from src.models.model_objects.cash_objects import (
    CashTransaction,
    CategorizedCashTransaction,
    RefundTransaction,
)
from src.models.model_objects.security_objects import (
    SecurityTransaction,
    SecurityTransactionType,
)
from src.models.statistics.common_classes import TransactionBalance
lazy from src.models.base_classes.transaction import Transaction
lazy from src.models.model_objects.currency_objects import CashAmount, Currency

type AttributeBalance = TransactionBalance[
    CategorizedCashTransaction | SecurityTransaction
]


@dataclass
class AttributeStats:
    attribute: Attribute
    no_of_transactions: int
    # None if there is no base currency. The Tag and Payee forms can still be opened
    # then, for example to add tags to a new file before adding any currency.
    balance: CashAmount | None
    transactions: set[CategorizedCashTransaction | SecurityTransaction] = field(
        default_factory=set
    )

    @property
    def known_balance(self) -> CashAmount:
        """Balance for callers which require a base currency."""
        if self.balance is None:
            raise ValueError("There is no balance without a base Currency.")
        return self.balance


def calculate_periodic_totals_and_averages(
    periodic_stats: Mapping[str, Sequence[AttributeStats]], currency: Currency
) -> tuple[
    dict[str, AttributeBalance],
    dict[Attribute, AttributeBalance],
    dict[Attribute, AttributeBalance],
    dict[Attribute, AttributeBalance],
    dict[Attribute, AttributeBalance],
    dict[Attribute, AttributeBalance],
    dict[Attribute, AttributeBalance],
]:
    """Returns a tuple of (period_totals, attribute_averages, attribute_totals,
    income_attribute_averages, expense_attribute_averages, income_attribute_totals,
    expense_attribute_totals)"""

    def make_dict() -> defaultdict[Attribute, AttributeBalance]:
        return defaultdict(lambda: TransactionBalance(currency.zero_amount))

    def add_balance(
        target: dict[Attribute, AttributeBalance],
        attribute: Attribute,
        transactions: AbstractSet[CategorizedCashTransaction | SecurityTransaction],
        balance: CashAmount,
    ) -> None:
        target[attribute].add_transaction_balance(transactions, balance)

    def split_income_expense(
        transactions: set[CategorizedCashTransaction | SecurityTransaction],
    ) -> tuple[
        set[CategorizedCashTransaction | SecurityTransaction],
        set[CategorizedCashTransaction | SecurityTransaction],
    ]:
        income = {
            transaction
            for transaction in transactions
            if (
                isinstance(transaction, CategorizedCashTransaction)
                and transaction.get_amount().value_normalized > 0
            )
            or (
                isinstance(transaction, SecurityTransaction)
                and transaction.type_ == SecurityTransactionType.DIVIDEND
            )
        }
        return income, transactions - income

    def average_dict(
        source: dict[Attribute, AttributeBalance],
    ) -> dict[Attribute, AttributeBalance]:
        return {
            attr: TransactionBalance(
                src.balance / len(periodic_stats), src.transactions
            )
            for attr, src in source.items()
        }

    def get_transaction_amount(
        transaction: CategorizedCashTransaction | SecurityTransaction,
        attribute: Attribute,
        currency: Currency,
    ) -> CashAmount:
        return (
            transaction.get_amount_for_tag(attribute).convert(
                currency, transaction.date_
            )
            if attribute.type_ == AttributeType.TAG
            else transaction.get_amount().convert(currency, transaction.date_)
        )

    period_totals: dict[str, AttributeBalance] = {}
    attribute_totals = make_dict()
    income_attribute_totals = make_dict()
    expense_attribute_totals = make_dict()

    for period, stats in periodic_stats.items():
        total_period_balance: AttributeBalance = TransactionBalance(
            currency.zero_amount
        )

        for stat in stats:
            total_period_balance.transactions |= stat.transactions
            total_period_balance.balance += stat.balance

            add_balance(
                attribute_totals,
                stat.attribute,
                stat.transactions,
                stat.known_balance,
            )

            # split income/expense and update respective totals
            income_tx, expense_tx = split_income_expense(stat.transactions)
            add_balance(
                income_attribute_totals,
                stat.attribute,
                income_tx,
                sum(
                    (
                        get_transaction_amount(transaction, stat.attribute, currency)
                        for transaction in income_tx
                    ),
                    start=currency.zero_amount,
                ),
            )
            add_balance(
                expense_attribute_totals,
                stat.attribute,
                expense_tx,
                sum(
                    (
                        get_transaction_amount(transaction, stat.attribute, currency)
                        for transaction in expense_tx
                    ),
                    start=currency.zero_amount,
                ),
            )

        period_totals[period] = total_period_balance

    attribute_averages = average_dict(attribute_totals)
    income_attribute_averages = average_dict(income_attribute_totals)
    expense_attribute_averages = average_dict(expense_attribute_totals)

    return (
        period_totals,
        attribute_averages,
        dict(attribute_totals),
        income_attribute_averages,
        expense_attribute_averages,
        dict(income_attribute_totals),
        dict(expense_attribute_totals),
    )


def calculate_periodic_attribute_stats(
    transactions: Collection[CategorizedCashTransaction | SecurityTransaction],
    base_currency: Currency,
    all_attributes: Collection[Attribute],
    period_format: str = "%B %Y",
) -> dict[str, tuple[AttributeStats, ...]]:
    transactions = sorted(transactions, key=lambda x: x.chronological_key)

    start_date = transactions[0].datetime_
    end_date = transactions[-1].datetime_

    transactions_by_period: dict[
        str, list[CategorizedCashTransaction | SecurityTransaction]
    ] = {}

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

    stats_dict: dict[str, tuple[AttributeStats, ...]] = {}
    for period, transactions in transactions_by_period.items():
        period_stats = calculate_attribute_stats(
            transactions, base_currency, all_attributes
        )
        stats_dict[period] = tuple(period_stats.values())

    return stats_dict


def calculate_attribute_stats(
    transactions: Collection[Transaction],
    base_currency: Currency | None,
    all_attributes: Collection[Attribute],
) -> dict[Attribute, AttributeStats]:
    """Build AttributeStats for each attribute in all_attributes."""

    attribute_types = {attr.type_ for attr in all_attributes}
    if len(attribute_types) > 1:
        raise ValueError("All Attributes must be of the same type_.")

    attribute_type = attribute_types.pop() if attribute_types else None

    # Initialize stats dict with zero balances
    stats_dict: dict[Attribute, AttributeStats] = {
        attr: AttributeStats(
            attr,
            0,
            base_currency.zero_amount if base_currency else None,
        )
        for attr in all_attributes
    }

    if base_currency is None:
        return stats_dict

    for transaction in transactions:
        if not isinstance(
            transaction, (CashTransaction, RefundTransaction, SecurityTransaction)
        ) or (
            isinstance(transaction, SecurityTransaction)
            and transaction.type_ != SecurityTransactionType.DIVIDEND
        ):
            continue

        if attribute_type == AttributeType.TAG:
            for tag in transaction.tags:
                add_to_stats(stats_dict[tag], transaction)
        elif isinstance(payee := getattr(transaction, "payee", None), Attribute):
            add_to_stats(stats_dict[payee], transaction)

    return stats_dict


def split_attribute_stats(
    stats: AttributeStats, base_currency: Currency
) -> tuple[AttributeStats, AttributeStats]:
    """Return (income_stats, expense_stats)."""

    income_stats = AttributeStats(stats.attribute, 0, base_currency.zero_amount)
    expense_stats = AttributeStats(stats.attribute, 0, base_currency.zero_amount)

    for transaction in stats.transactions:
        target = (
            income_stats
            if (
                (
                    isinstance(transaction, CategorizedCashTransaction)
                    and transaction.get_amount().value_normalized > 0
                )
                or (
                    isinstance(transaction, SecurityTransaction)
                    and transaction.type_ == SecurityTransactionType.DIVIDEND
                )
            )
            else expense_stats
        )
        add_to_stats(target, transaction)

    return income_stats, expense_stats


def add_to_stats(
    target: AttributeStats,
    transaction: CategorizedCashTransaction | SecurityTransaction,
) -> None:
    if target.attribute.type_ == AttributeType.TAG:
        amount = transaction.get_amount_for_tag(target.attribute)
        if amount.value_normalized != 0:
            target.balance = target.known_balance + amount.convert(
                target.known_balance.currency, transaction.date_
            )
            target.transactions.add(transaction)
            target.no_of_transactions += 1
    else:
        target.balance = target.known_balance + transaction.get_amount().convert(
            target.known_balance.currency, transaction.date_
        )
        target.transactions.add(transaction)
        target.no_of_transactions += 1
