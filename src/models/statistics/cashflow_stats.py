from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from enum import Enum, auto
lazy from collections.abc import Collection

from src.models.model_objects.cash_objects import (
    CashAccount,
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
from src.models.statistics.common_classes import TransactionBalance
lazy from src.models.base_classes.account import Account
lazy from src.models.base_classes.transaction import Transaction
lazy from src.models.model_objects.currency_objects import Currency


class PeriodType(Enum):
    MONTH = auto()
    YEAR = auto()


@dataclass
class Period:
    name: str
    start: date
    end: date

    def __eq__(self, /, __value: object) -> bool:
        if not isinstance(__value, Period):
            return NotImplemented
        return (
            self.name == __value.name
            and self.start == __value.start
            and self.end == __value.end
        )

    def __hash__(self) -> int:
        return hash((self.name, self.start, self.end))

    def __repr__(self) -> str:
        return f"Period({self.name})"


class CashFlowStats:
    __slots__ = (
        "delta_neutral",
        "delta_performance",
        "delta_performance_currencies",
        "delta_performance_securities",
        "delta_total",
        "expenses",
        "incomes",
        "inflows",
        "initial_balances",
        "inward_transfers",
        "outflows",
        "outward_transfers",
        "period",
        "refunds",
        "savings_rate",
    )

    def __init__(self, base_currency: Currency) -> None:
        self.incomes = TransactionBalance(base_currency.zero_amount)
        self.expenses = TransactionBalance(base_currency.zero_amount)
        self.refunds = TransactionBalance(base_currency.zero_amount)
        self.inward_transfers = TransactionBalance(base_currency.zero_amount)
        self.outward_transfers = TransactionBalance(base_currency.zero_amount)
        self.initial_balances = base_currency.zero_amount

        self.delta_total = base_currency.zero_amount
        self.delta_neutral = TransactionBalance(base_currency.zero_amount)
        self.delta_performance = base_currency.zero_amount
        self.delta_performance_securities = base_currency.zero_amount
        self.delta_performance_currencies = base_currency.zero_amount

        self.inflows = TransactionBalance(base_currency.zero_amount)
        self.outflows = TransactionBalance(base_currency.zero_amount)

        self.savings_rate = Decimal(0)

        self.period = ""

    def __repr__(self) -> str:
        return f"CashFlowStats({self.period})"


def calculate_cash_flow(
    transactions: Collection[Transaction],
    accounts: Collection[Account],
    base_currency: Currency,
    start_date: date | None = None,
    end_date: date | None = None,
) -> CashFlowStats:
    """Transactions after the end date are skipped."""

    stats = CashFlowStats(base_currency)

    transactions = sorted(transactions, key=lambda x: x.chronological_key)
    if end_date is None:
        end_date = transactions[-1].date_
    if start_date is None:
        start_date = min(transactions[0].date_, end_date)

    start_balance = base_currency.zero_amount
    end_balance = base_currency.zero_amount
    delta_security = base_currency.zero_amount
    for account in accounts:
        # start balance is the ending balance of previous day
        _start_balance = account.get_balance(
            base_currency, start_date - timedelta(days=1)
        )
        _end_balance = account.get_balance(base_currency, end_date)
        start_balance += _start_balance
        end_balance += _end_balance
        if isinstance(account, CashAccount):
            initial_balance_date = account.initial_balance_date
            if start_date <= initial_balance_date <= end_date:
                stats.initial_balances += account.initial_balance.convert(
                    base_currency, initial_balance_date
                )
        else:
            delta_security -= _start_balance
            delta_security += _end_balance

    for transaction in transactions:
        date_ = transaction.date_
        if date_ > end_date:
            break
        if date_ < start_date:
            raise ValueError(f"Unexpected Transaction date: {date_}")
        if isinstance(transaction, CashTransaction):
            if transaction.type_ == CashTransactionType.INCOME:
                stats.incomes.balance += transaction.amount.convert(
                    base_currency, date_
                )
                stats.incomes.transactions.add(transaction)
            else:
                stats.expenses.balance += transaction.amount.convert(
                    base_currency, date_
                )
                stats.expenses.transactions.add(transaction)
        elif isinstance(transaction, RefundTransaction):
            stats.refunds.balance += transaction.amount.convert(base_currency, date_)
            stats.refunds.transactions.add(transaction)
        elif isinstance(transaction, CashTransfer):
            if transaction.sender in accounts and transaction.recipient in accounts:
                continue
            if transaction.sender in accounts:
                stats.outward_transfers.balance += transaction.amount_sent.convert(
                    base_currency, date_
                )
                stats.outward_transfers.transactions.add(transaction)
            if transaction.recipient in accounts:
                stats.inward_transfers.balance += transaction.amount_received.convert(
                    base_currency, date_
                )
                stats.inward_transfers.transactions.add(transaction)
        elif isinstance(transaction, SecurityTransaction):
            amount = transaction.amount.convert(base_currency, date_)
            is_buy = transaction.type_ == SecurityTransactionType.BUY
            if transaction.security_account in accounts:
                delta_security += -amount if is_buy else amount
                if transaction.cash_account in accounts:
                    continue
                flow = stats.inward_transfers if is_buy else stats.outward_transfers
            else:
                flow = stats.outward_transfers if is_buy else stats.inward_transfers
            flow.balance += amount
            flow.transactions.add(transaction)
        elif isinstance(transaction, SecurityTransfer):
            if transaction.sender in accounts and transaction.recipient in accounts:
                continue
            price = transaction.security.get_price(date_)
            amount = (transaction.shares * price).convert(base_currency, date_)
            if transaction.sender in accounts:
                delta_security += amount
                stats.outward_transfers.balance += amount
                stats.outward_transfers.transactions.add(transaction)
            else:
                delta_security -= amount
                stats.inward_transfers.balance += amount
                stats.inward_transfers.transactions.add(transaction)

    stats.inflows = stats.incomes + stats.inward_transfers + stats.refunds
    stats.inflows.balance += stats.initial_balances
    stats.outflows = stats.expenses + stats.outward_transfers

    stats.delta_total = end_balance - start_balance  # net growth
    stats.delta_neutral = stats.inflows - stats.outflows  # cash flow
    stats.delta_performance = (  # gain/loss
        stats.delta_total - stats.delta_neutral.balance
    )
    stats.delta_performance_securities = delta_security
    stats.delta_performance_currencies = (
        stats.delta_performance - stats.delta_performance_securities
    )

    savings_rate_eligible_inflow = (
        stats.incomes.balance + stats.inward_transfers.balance + stats.initial_balances
    )
    if savings_rate_eligible_inflow.value_normalized != 0:
        stats.savings_rate = stats.delta_neutral.balance / savings_rate_eligible_inflow
    else:
        stats.savings_rate = Decimal("NaN")

    return stats


def calculate_periodic_cash_flow(
    transactions: Collection[Transaction],
    accounts: Collection[Account],
    base_currency: Currency,
    period_type: PeriodType,
    start_date: date | None,
    end_date: date | None,
) -> tuple[CashFlowStats, ...]:
    transactions = sorted(transactions, key=lambda x: x.chronological_key)
    end_date = transactions[-1].date_ if end_date is None else end_date
    if start_date is None:
        start_date = min(transactions[0].date_, end_date)

    periods = get_periods(start_date, end_date, period_type)
    period_format = "%Y" if period_type == PeriodType.YEAR else "%b %Y"

    transactions_by_period: dict[Period, list[Transaction]] = {}
    for period in periods.values():
        transactions_by_period[period] = []

    # separate transactions into bins by period
    for transaction in transactions:
        if transaction.date_ > end_date:
            break
        key = transaction.datetime_.strftime(period_format)
        period = periods[key]
        transactions_by_period[period].append(transaction)

    stats_list: list[CashFlowStats] = []
    for period, transactions in transactions_by_period.items():
        stats = calculate_cash_flow(
            transactions,
            accounts,
            base_currency,
            start_date=period.start,
            end_date=period.end,
        )
        stats.period = period.name
        stats_list.append(stats)

    _stats_list = stats_list.copy()
    _stats_list.append(calculate_average_cash_flow(stats_list, base_currency))
    _stats_list.append(calculate_total_cash_flow(stats_list, base_currency))

    return tuple(_stats_list)


def calculate_average_cash_flow(
    stats_list: Collection[CashFlowStats], base_currency: Currency
) -> CashFlowStats:
    average = CashFlowStats(base_currency)
    average.period = "Average"
    periods = len(stats_list)
    savings_rates = [
        stats.savings_rate for stats in stats_list if not stats.savings_rate.is_nan()
    ]
    for stats in stats_list:
        average.incomes += stats.incomes
        average.inward_transfers += stats.inward_transfers
        average.refunds += stats.refunds
        average.initial_balances += stats.initial_balances
        average.inflows += stats.inflows
        average.expenses += stats.expenses
        average.outward_transfers += stats.outward_transfers
        average.outflows += stats.outflows
        average.delta_neutral += stats.delta_neutral
        average.delta_total += stats.delta_total
        average.delta_performance += stats.delta_performance
        average.delta_performance_securities += stats.delta_performance_securities
        average.delta_performance_currencies += stats.delta_performance_currencies

    average.incomes /= periods
    average.inward_transfers /= periods
    average.refunds /= periods
    average.initial_balances /= periods
    average.inflows /= periods
    average.expenses /= periods
    average.outward_transfers /= periods
    average.outflows /= periods
    average.delta_neutral /= periods
    average.delta_total /= periods
    average.delta_performance /= periods
    average.delta_performance_securities /= periods
    average.delta_performance_currencies /= periods
    average.savings_rate = (
        sum(savings_rates, start=Decimal(0)) / len(savings_rates)
        if savings_rates
        else Decimal("NaN")
    )

    return average


def calculate_total_cash_flow(
    stats_list: Collection[CashFlowStats], base_currency: Currency
) -> CashFlowStats:
    total = CashFlowStats(base_currency)
    total.period = "Total"
    for stats in stats_list:
        total.incomes += stats.incomes
        total.inward_transfers += stats.inward_transfers
        total.refunds += stats.refunds
        total.initial_balances += stats.initial_balances
        total.inflows += stats.inflows
        total.expenses += stats.expenses
        total.outward_transfers += stats.outward_transfers
        total.outflows += stats.outflows
        total.delta_neutral += stats.delta_neutral
        total.delta_total += stats.delta_total
        total.delta_performance += stats.delta_performance
        total.delta_performance_securities += stats.delta_performance_securities
        total.delta_performance_currencies += stats.delta_performance_currencies

    total.savings_rate = Decimal("NaN")
    return total


def get_periods(
    start_date: date, end_date: date, type_: PeriodType
) -> dict[str, Period]:
    periods: list[Period] = []
    if type_ == PeriodType.MONTH:
        earliest_period_name = start_date.strftime("%b %Y")
        earliest_period_start = start_date
        earliest_period_end = get_last_day_of_month(earliest_period_start)
        earliest_period_end = min(earliest_period_end, end_date)
        earliest_period = Period(
            name=earliest_period_name,
            start=earliest_period_start,
            end=earliest_period_end,
        )
        periods.append(earliest_period)
        while end_date > periods[-1].end:
            period_start = periods[-1].end + timedelta(days=1)
            period_end = get_last_day_of_month(period_start)
            period_end = min(period_end, end_date)
            period_name = period_start.strftime("%b %Y")
            period = Period(
                name=period_name,
                start=period_start,
                end=period_end,
            )
            periods.append(period)
    elif type_ == PeriodType.YEAR:
        earliest_period_name = start_date.strftime("%Y")
        earliest_period_start = start_date
        earliest_period_end = start_date.replace(month=12, day=31)
        earliest_period_end = min(earliest_period_end, end_date)
        earliest_period = Period(
            name=earliest_period_name,
            start=earliest_period_start,
            end=earliest_period_end,
        )
        periods.append(earliest_period)
        while end_date > periods[-1].end:
            period_start = periods[-1].end + timedelta(days=1)
            period_end = period_start.replace(year=period_start.year + 1) - timedelta(
                days=1
            )
            period_end = min(period_end, end_date)
            period_name = period_start.strftime("%Y")
            period = Period(
                name=period_name,
                start=period_start,
                end=period_end,
            )
            periods.append(period)
    return {period.name: period for period in periods}


def get_last_day_of_month(any_day: date) -> date:
    # The day 28 exists in every month. 4 days later, it's always next month
    next_month = any_day.replace(day=28) + timedelta(days=4)
    # subtracting the number of the current day brings us back one month
    return next_month - timedelta(days=next_month.day)
