from decimal import Decimal
from typing import Self
lazy from collections.abc import Collection
lazy from collections.abc import Set as AbstractSet

lazy from src.models.base_classes.transaction import Transaction
lazy from src.models.model_objects.currency_objects import CashAmount


class TransactionBalance:
    """Class of a CashAmount balance and a set of CashTransactions and
    RefundTransactions related to that balance."""

    def __init__(
        self,
        balance: CashAmount,
        transactions: Collection[Transaction] | None = None,
    ) -> None:
        self.balance = balance
        if transactions is not None:
            self.transactions: set[Transaction] = set(transactions)
        else:
            self.transactions = set()

    def __repr__(self) -> str:
        return (
            f"TransactionBalance({self.balance.to_str_normalized()}, len={len(self)})"
        )

    def __len__(self) -> int:
        return len(self.transactions)

    def __add__(self, other: Self) -> TransactionBalance:
        return TransactionBalance(
            self.balance + other.balance, self.transactions.union(other.transactions)
        )

    def __sub__(self, other: Self) -> TransactionBalance:
        return TransactionBalance(
            self.balance - other.balance, self.transactions.union(other.transactions)
        )

    def __truediv__(self, /, other: object) -> TransactionBalance:
        if not isinstance(other, int | Decimal):
            return NotImplemented
        return TransactionBalance(self.balance / other, self.transactions)

    def add_transaction_balance(
        self,
        transactions: AbstractSet[Transaction],
        balance: CashAmount,
    ) -> None:
        self.transactions = self.transactions.union(transactions)
        self.balance += balance
