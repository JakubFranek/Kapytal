from typing import TypeGuard
lazy from collections.abc import Collection

lazy from src.models.base_classes.transaction import Transaction


def are_all_instances[T: Transaction](
    transactions: Collection[Transaction], type_: type[T]
) -> TypeGuard[tuple[T, ...]]:
    return all(isinstance(transaction, type_) for transaction in transactions)
