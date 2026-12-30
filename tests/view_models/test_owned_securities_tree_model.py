from datetime import datetime
from typing import Any
from unittest.mock import Mock

import pytest
from PyQt6.QtCore import QModelIndex, QSortFilterProxyModel, Qt
from PyQt6.QtWidgets import QTreeView, QWidget
from src.models.model_objects.security_objects import SecurityTransactionType
from src.models.statistics.security_stats import SecurityStatsData
from src.models.user_settings import user_settings
from src.view_models.securities_overview_tree_model import SecuritiesOverviewTreeModel
from tests.models.test_record_keeper import (
    get_preloaded_record_keeper_with_various_transactions,
)
from tests.view_models.get_rows import SORT_ROLE, get_headers, get_rows
lazy from pytestqt.modeltest import ModelTester
lazy from pytestqt.qtbot import QtBot
lazy from src.models.record_keeper import RecordKeeper


def test_owned_securities_tree_model(qtbot: QtBot, qtmodeltester: ModelTester) -> None:
    parent = QWidget()
    qtbot.add_widget(parent)
    view = QTreeView(parent)
    record_keeper = get_preloaded_record_keeper_with_various_transactions()

    proxy = QSortFilterProxyModel(parent)
    model = SecuritiesOverviewTreeModel(
        tree_view=view,
        proxy=proxy,
    )
    model.load_data(
        SecurityStatsData(
            record_keeper.securities,
            record_keeper.security_accounts,
            record_keeper.base_currency,
        )
    )
    proxy.setSourceModel(model)
    view.setModel(proxy)

    assert model.rowCount(QModelIndex()) > 0
    qtmodeltester.check(model)


def _get_model(record_keeper: RecordKeeper) -> SecuritiesOverviewTreeModel:
    model = SecuritiesOverviewTreeModel(Mock(), Mock())
    model.load_data(
        SecurityStatsData(
            record_keeper.securities,
            record_keeper.security_accounts,
            record_keeper.get_currency("CZK"),
        )
    )
    return model


# type, security, accounts and total
CONTENTS = {
    "Name": ["ETF", "World", "Broker", "Broker 2", "Total"],
    "Shares Owned": [None, "8", "5", "3", None],
    "Shares Bought": [None, "10", "10", "0", None],
    "Shares Sold": [None, "2", "2", "0", None],
    "Shares Transferred": [None, "0", "-3", "3", None],
    "Native Amount": ["96.00 EUR", "96.00 EUR", "60.00 EUR", "36.00 EUR", "96.00 EUR"],
    "Base Amount": [
        "2,496.00 CZK",
        "2,496.00 CZK",
        "1,560.00 CZK",
        "936.00 CZK",
        "2,496.00 CZK",
    ],
    "Market Price": [None, "12.00 EUR", "12.00 EUR", "12.00 EUR", None],
    "Avg. Buy Price": [None, "10.00 EUR", "10.00 EUR", "10.00 EUR", None],
    "Avg. Sell Price": [None, "11.00 EUR", "11.00 EUR", "0.00 EUR", None],
    "Avg. Dividend": [None, "0.50 EUR", "0.50 EUR", "0.00 EUR", None],
    "Native Gain (T)": ["22.00 EUR", "22.00 EUR", "16.00 EUR", "6.00 EUR", "22.00 EUR"],
    "Base Gain (T)": [
        "646.00 CZK",
        "646.00 CZK",
        "460.00 CZK",
        "186.00 CZK",
        "646.00 CZK",
    ],
    "Currency Gain (T)": [
        "74.00 CZK",
        "74.00 CZK",
        "44.00 CZK",
        "30.00 CZK",
        "74.00 CZK",
    ],
    "Native Return (T)": ["22.00 %", "22.00 %", "22.86 %", "20.00 %", "22.00 %"],
    "Native Gain (R)": ["6.00 EUR", "6.00 EUR", "6.00 EUR", "0.00 EUR", "6.00 EUR"],
    "Native Dividends (R)": [
        "4.00 EUR",
        "4.00 EUR",
        "4.00 EUR",
        "0.00 EUR",
        "4.00 EUR",
    ],
    "Native Gain (U)": ["16.00 EUR", "16.00 EUR", "10.00 EUR", "6.00 EUR", "16.00 EUR"],
    "Base Return (U)": ["24.80 %"] * 5,
}


def _get_columns(
    model: SecuritiesOverviewTreeModel, role: int = Qt.ItemDataRole.DisplayRole
) -> dict[str, list[Any]]:
    """The accounts are sorted, because their order is not defined."""

    rows = get_rows(model, role)
    rows[2:4] = sorted(rows[2:4], key=lambda row: row[0])
    return dict(
        zip(get_headers(model), map(list, zip(*rows, strict=True)), strict=True)
    )


def test_contents(record_keeper: RecordKeeper) -> None:
    """The rows are a security type, its security, both accounts and the total. IRR
    depends on today, so it is not checked."""

    model = _get_model(record_keeper)
    columns = _get_columns(model)
    assert {header: columns[header] for header in CONTENTS} == CONTENTS

    columns = _get_columns(model, SORT_ROLE)
    lowest = float("-inf")
    assert columns["Shares Owned"] == [lowest, 8.0, 5.0, 3.0, lowest]
    assert columns["Base Amount"] == [2496.0, 2496.0, 1560.0, 936.0, 2496.0]


def test_average_buy_price_of_sold_shares(record_keeper: RecordKeeper) -> None:
    """The cell is empty, as there are no shares which it could describe."""

    record_keeper.add_security_transaction(
        "Sell",
        datetime(2024, 3, 1, tzinfo=user_settings.settings.time_zone),
        SecurityTransactionType.SELL,
        "World",
        3,
        11,
        "Broker 2",
        "Bank/Euros",
    )
    model = _get_model(record_keeper)

    averages = [None, "10.00 EUR", "10.00 EUR", None, None]
    assert _get_columns(model)["Avg. Buy Price"] == averages
    lowest = float("-inf")
    sort_data = _get_columns(model, SORT_ROLE)["Avg. Buy Price"]
    assert sort_data == [lowest, 10.0, 10.0, lowest, lowest]


@pytest.mark.xfail(strict=True, reason="02-B20")
def test_realized_return_of_total(record_keeper: RecordKeeper) -> None:
    """A total of one security has the same return as the security: 2 EUR from 20 EUR
    of sold shares and dividends of 4 EUR from 100 EUR of bought shares."""

    returns = _get_columns(_get_model(record_keeper))["Native Return (R)"]
    assert returns == ["14.00 %", "14.00 %", "14.00 %", "0.00 %", "14.00 %"]


@pytest.mark.xfail(strict=True, reason="03-B8")
def test_show_dividend_amounts(record_keeper: RecordKeeper) -> None:
    """The columns are shown if there is a dividend."""

    assert _get_model(record_keeper).show_dividend_amounts()
