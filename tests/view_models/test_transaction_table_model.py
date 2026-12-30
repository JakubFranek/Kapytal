from typing import Any
from unittest.mock import Mock

from PyQt6.QtCore import QModelIndex, Qt
from PyQt6.QtWidgets import QWidget
from src.models.model_objects.cash_objects import CashAccount
from src.presenters.widget.transactions_presenter import (
    TransactionsPresenter,
)
from src.view_models.transaction_table_model import TransactionTableModel
from src.views.widgets.transaction_table_widget import TransactionTableWidget
from tests.models.test_record_keeper import (
    get_preloaded_record_keeper_with_various_transactions,
)
from tests.view_models.get_rows import SORT_ROLE, get_headers, get_rows
lazy from pytestqt.modeltest import ModelTester
lazy from pytestqt.qtbot import QtBot
lazy from src.models.record_keeper import RecordKeeper


def test_transaction_table_model(qtbot: QtBot, qtmodeltester: ModelTester) -> None:
    parent = QWidget()
    qtbot.add_widget(parent)
    view = TransactionTableWidget(parent)
    record_keeper = get_preloaded_record_keeper_with_various_transactions()

    presenter = TransactionsPresenter(view=view, record_keeper=record_keeper)

    model = TransactionTableModel(
        view=view.tableView,
        proxy_viewside=presenter._proxy_regex_sort_filter,
        proxy_sourceside=presenter._proxy_transaction_filter,
    )
    model.load_data(
        record_keeper.transactions,
        dict(record_keeper.transaction_uuid_dict),
        record_keeper.base_currency,
    )

    assert model.rowCount(QModelIndex()) > 0
    qtmodeltester.check(model)


def _get_model(record_keeper: RecordKeeper) -> TransactionTableModel:
    model = TransactionTableModel(Mock(), Mock(), Mock())
    model.load_data(
        record_keeper.transactions,
        dict(record_keeper.transaction_uuid_dict),
        record_keeper.base_currency,
    )
    return model


def _get_filled_cells(
    model: TransactionTableModel, role: int, empty: object
) -> dict[str, dict[str, Any]]:
    headers = get_headers(model)
    rows = [dict(zip(headers, row, strict=True)) for row in get_rows(model, role)]
    return {
        row.pop("Description"): {
            header: value
            for header, value in row.items()
            if value != empty and header not in {"UUID", "Date & time created"}
        }
        for row in rows
    }


def test_contents(record_keeper: RecordKeeper) -> None:
    """All types of transactions, with the balances of the only shown account. The
    native amount is shown only if it is not in the base currency."""

    model = _get_model(record_keeper)
    model.valid_accounts = [record_keeper.get_account("Bank/Euros", CashAccount)]
    assert _get_filled_cells(model, Qt.ItemDataRole.DisplayRole, "") == {
        "Wage": {
            "Date": "05.01.2024",
            "Type": "Income",
            "From": "Employer",
            "To": "Bank/Crowns",
            "Base Amount": "10,000.00 CZK",
            "Category": "Salary",
        },
        "Food": {
            "Date": "10.01.2024",
            "Type": "Expense (20 % Refunded)",
            "From": "Bank/Crowns",
            "To": "Shop",
            "Base Amount": "-500.00 CZK",
            "Category": "Food/[Groceries (300.00 CZK) + Restaurants (200.00 CZK)]",
            "Tags": "Shared (250.00 CZK)",
        },
        "Bad food": {
            "Date": "20.01.2024",
            "Type": "Refund (20 %)",
            "From": "Shop",
            "To": "Bank/Crowns",
            "Base Amount": "100.00 CZK",
            "Category": "Food/[Groceries (100.00 CZK) + Restaurants (0.00 CZK)]",
            "Tags": "Shared (50.00 CZK)",
        },
        "Exchange": {
            "Date": "01.02.2024",
            "Type": "Cash Transfer",
            "From": "Bank/Crowns",
            "To": "Bank/Euros",
            "Amount Sent": "-2,500.00 CZK",
            "Amount Received": "100.00 EUR",
            "Balance": "200.00 EUR",
            "Tags": "Trip",
        },
        "Buy": {
            "Date": "05.02.2024",
            "Type": "Buy",
            "From": "Bank/Euros",
            "To": "Broker",
            "Native Amount": "-100.00 EUR",
            "Base Amount": "-2,500.00 CZK",
            "Security": "WRLD",
            "Shares": "10",
            "Amount per Share": "10.00 EUR",
            "Balance": "100.00 EUR",
        },
        "Sell": {
            "Date": "10.02.2024",
            "Type": "Sell",
            "From": "Broker",
            "To": "Bank/Euros",
            "Native Amount": "22.00 EUR",
            "Base Amount": "550.00 CZK",
            "Security": "WRLD",
            "Shares": "-2",
            "Amount per Share": "11.00 EUR",
            "Balance": "122.00 EUR",
        },
        "Dividend": {
            "Date": "15.02.2024",
            "Type": "Dividend",
            "From": "Broker",
            "To": "Bank/Euros",
            "Native Amount": "4.00 EUR",
            "Base Amount": "100.00 CZK",
            "Security": "WRLD",
            "Shares": "8",
            "Amount per Share": "0.50 EUR",
            "Balance": "126.00 EUR",
        },
        "Move": {
            "Date": "20.02.2024",
            "Type": "Security Transfer",
            "From": "Broker",
            "To": "Broker 2",
            "Security": "WRLD",
            "Shares": "3",
        },
        "Lunch": {
            "Date": "05.03.2024",
            "Type": "Expense",
            "From": "Bank/Euros",
            "To": "Bistro",
            "Native Amount": "-10.00 EUR",
            "Base Amount": "-260.00 CZK",
            "Balance": "116.00 EUR",
            "Category": "Food/Restaurants",
        },
    }


def test_sort_values(record_keeper: RecordKeeper) -> None:
    """Numbers are sorted as numbers. A missing number is below all others."""

    model = _get_model(record_keeper)
    model.valid_accounts = [record_keeper.get_account("Bank/Euros", CashAccount)]
    rows = _get_filled_cells(model, SORT_ROLE, float("-inf"))

    def get_numbers(description: str) -> dict[str, float]:
        cells = rows[description].items()
        return {key: value for key, value in cells if isinstance(value, float)}

    assert get_numbers("Wage") == {"Native Amount": 10000.0, "Base Amount": 10000.0}
    assert get_numbers("Exchange") == {
        "Amount Sent": -2500.0,
        "Amount Received": 100.0,
        "Balance": 200.0,
    }
    assert get_numbers("Sell") == {
        "Native Amount": 22.0,
        "Base Amount": 550.0,
        "Shares": -2.0,
        "Amount per Share": 11.0,
        "Balance": 122.0,
    }
    assert get_numbers("Move") == {"Shares": 3.0}
    dates = [row["Date"] for row in rows.values()]
    assert dates == sorted(dates)


def test_balance_is_shown_for_one_cash_account_only(
    record_keeper: RecordKeeper,
) -> None:
    """The balance would not make sense for several accounts or for securities."""

    model = _get_model(record_keeper)
    balance_column = get_headers(model).index("Balance")
    for accounts in (
        [],
        record_keeper.cash_accounts,
        record_keeper.security_accounts[:1],
    ):
        model.valid_accounts = accounts
        assert {row[balance_column] for row in get_rows(model)} == {""}
