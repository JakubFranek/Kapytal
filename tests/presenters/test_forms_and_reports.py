from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import Mock
lazy from collections.abc import Callable

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QMessageBox,
    QTreeView,
    QWidget,
)
from src.models.model_objects.attributes import CategoryType
from src.models.model_objects.currency_objects import CashAmount
from src.models.record_keeper import RecordKeeper
from src.models.transaction_filters.base_transaction_filter import FilterMode
from src.presenters.form import currency_form_presenter, security_form_presenter
from src.presenters.main_presenter import MainPresenter
from src.presenters.reports.net_worth_report_presenter import NetWorthReportPresenter
from src.utilities.not_none import not_none
from src.views.dialogs.set_exchange_rate_dialog import SetExchangeRateDialog
from src.views.dialogs.set_security_price_dialog import SetSecurityPriceDialog
from src.views.forms.category_form import CategoryForm
from src.views.forms.currency_form import CurrencyForm
from src.views.forms.payee_form import PayeeForm
from src.views.forms.quotes_update_form import QuotesUpdateForm
from src.views.forms.security_form import SecurityForm
from src.views.forms.settings_form import SettingsForm
from src.views.forms.tag_form import TagForm
from src.views.main_view import MainView
from src.views.reports.attribute_report import AttributeReport
from src.views.reports.cashflow_periodic_report import CashFlowPeriodicReport
from src.views.reports.cashflow_total_report import CashFlowTotalReport
from src.views.reports.category_report import CategoryReport
from src.views.reports.table_and_line_chart_report import TableAndLineChartReport
from src.views.reports.tree_and_sunburst_report import TreeAndSunburstReport
from tests.models.test_assets.example_record_keeper import create_example_record_keeper
from tests.view_models.get_rows import get_headers, get_rows
lazy from pytestqt.qtbot import QtBot

FORMS = {
    "signal_open_currency_form": CurrencyForm,
    "signal_open_security_form": SecurityForm,
    "signal_open_payee_form": PayeeForm,
    "signal_open_tag_form": TagForm,
    "signal_open_category_form": CategoryForm,
    "signal_open_settings_form": SettingsForm,
    "signal_update_quotes": QuotesUpdateForm,
}
REPORTS = {
    "signal_net_worth_accounts_report": TreeAndSunburstReport,
    "signal_net_worth_asset_type_report": TreeAndSunburstReport,
    "signal_net_worth_time_report": TableAndLineChartReport,
    "signal_tag_monthly_report": AttributeReport,
    "signal_tag_annual_report": AttributeReport,
    "signal_payee_monthly_report": AttributeReport,
    "signal_payee_annual_report": AttributeReport,
    "signal_category_monthly_report": CategoryReport,
    "signal_category_annual_report": CategoryReport,
    "signal_cash_flow_montly_report": CashFlowPeriodicReport,
    "signal_cash_flow_annual_report": CashFlowPeriodicReport,
    "signal_cash_flow_total_report": CashFlowTotalReport,
}
NET_WORTH_NOW = (
    "signal_net_worth_accounts_report",
    "signal_net_worth_asset_type_report",
)

NO_CURRENCY = "Set a base Currency before running this report."
NO_ACCOUNT = "Select at least one Account before running this report."
NO_TRANSACTIONS = (
    "This report cannot be run because there are no Transactions passing "
    "Transaction filter."
)
NO_EXCHANGE_RATE = "ConversionFactorNotFoundError"


def _only_currency() -> RecordKeeper:
    record_keeper = RecordKeeper()
    record_keeper.add_currency("CZK", 2)
    return record_keeper


def _no_transactions() -> RecordKeeper:
    """Everything in this file is new and unused. The security has no price and the
    exchange rate has no data."""

    record_keeper = _only_currency()
    record_keeper.add_currency("EUR", 2)
    record_keeper.add_exchange_rate("EUR", "CZK")
    record_keeper.add_account_group("Empty")
    record_keeper.add_cash_account("Euros", "EUR", 0, "")
    record_keeper.add_security_account("Broker")
    record_keeper.add_security("World", "WRLD", "ETF", "EUR", 0)
    record_keeper.add_category("Food", CategoryType.EXPENSE)
    record_keeper.add_payee("Shop")
    record_keeper.add_tag("Trip")
    return record_keeper


def _missing_exchange_rate() -> RecordKeeper:
    record_keeper = create_example_record_keeper()
    record_keeper.remove_exchange_rate("EUR/CZK")
    return record_keeper


def _exchange_rate_without_data() -> RecordKeeper:
    record_keeper = create_example_record_keeper()
    exchange_rate = record_keeper.get_exchange_rate("EUR/CZK")
    for date in tuple(exchange_rate.rate_history):
        exchange_rate.delete_rate(date)
    return record_keeper


def _round_exchange_rates() -> RecordKeeper:
    record_keeper = create_example_record_keeper()
    exchange_rate = record_keeper.get_exchange_rate("EUR/CZK")
    for date in tuple(exchange_rate.rate_history):
        exchange_rate.set_rate(date, 20)
    return record_keeper


def _security_without_price() -> RecordKeeper:
    record_keeper = create_example_record_keeper()
    security = record_keeper.get_security_by_name("World")
    for date in tuple(security.price_history):
        security.delete_price(date)
    return record_keeper


FILES = {
    "empty": RecordKeeper,
    "only currency": _only_currency,
    "no transactions": _no_transactions,
    "normal": create_example_record_keeper,
    "missing exchange rate": _missing_exchange_rate,
    "exchange rate without data": _exchange_rate_without_data,
    "round exchange rates": _round_exchange_rates,
    "security without price": _security_without_price,
}
# The other forms and reports open
EXPECTED_MESSAGES = {
    "empty": dict.fromkeys(REPORTS, NO_TRANSACTIONS)
    | dict.fromkeys(
        (
            *NET_WORTH_NOW,
            "signal_tag_monthly_report",
            "signal_tag_annual_report",
            "signal_payee_monthly_report",
            "signal_payee_annual_report",
        ),
        NO_CURRENCY,
    ),
    "only currency": dict.fromkeys(REPORTS, NO_TRANSACTIONS)
    | dict.fromkeys(NET_WORTH_NOW, NO_ACCOUNT),
    "no transactions": {
        report: NO_TRANSACTIONS for report in REPORTS if report not in NET_WORTH_NOW
    },
    "missing exchange rate": {
        signal: NO_EXCHANGE_RATE
        for signal in (
            "signal_open_payee_form",
            "signal_open_category_form",
            *REPORTS,
        )
        if "tag" not in signal  # tag amounts keep the currency of their transaction
    },
}


@pytest.fixture
def messages(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Collects the texts of message boxes, which would block the test."""

    texts: list[str] = []
    monkeypatch.setattr(QMessageBox, "exec", lambda box: texts.append(box.text()))
    return texts


@pytest.fixture
def load_file(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch, messages: list[str]
) -> Callable[[str], MainPresenter]:
    def load(file: str) -> MainPresenter:
        view = MainView()
        qtbot.add_widget(view)
        monkeypatch.setattr(
            view, "confirm_close", lambda: True
        )  # closed after the test
        presenter = MainPresenter(view, QApplication.instance())
        view.show()
        presenter.show_welcome_dialog()  # closed by loading the data
        presenter._load_record_keeper(FILES[file]())
        assert messages == []
        return presenter

    return load


def _open(qtbot: QtBot, view: MainView, signal: str) -> list[type]:
    """Returns the types of the opened windows, and closes them."""

    with qtbot.capture_exceptions() as exceptions:
        getattr(view, signal).emit()
        QApplication.processEvents()  # paints the window, which reads all model roles
        windows = [
            widget
            for widget in view.findChildren(QWidget)
            if widget.isWindow() and widget.isVisible()
        ]
        for window in windows:
            window.close()
    assert exceptions == [], signal
    return [type(window) for window in windows]


@pytest.mark.parametrize("file", FILES)
def test_open_forms_and_reports(
    qtbot: QtBot,
    load_file: Callable[[str], MainPresenter],
    messages: list[str],
    file: str,
) -> None:
    """Every form and report opens, or explains why it cannot. Nothing else, such as
    the busy dialog, stays open."""

    view = load_file(file)._view
    windows = FORMS | REPORTS

    for signal, window in windows.items():
        messages.clear()

        opened = _open(qtbot, view, signal)

        message = EXPECTED_MESSAGES.get(file, {}).get(signal)
        assert (signal, opened) == (signal, [window] if message is None else [])
        assert (signal, len(messages)) == (signal, 0 if message is None else 1)
        if message is not None:
            assert message in messages[0], signal


@pytest.mark.parametrize("file", FILES)
def test_open_security_account_and_filter_form(
    qtbot: QtBot,
    load_file: Callable[[str], MainPresenter],
    messages: list[str],
    file: str,
) -> None:
    """Two forms have no signal in the main window. They must open with any data."""

    presenter = load_file(file)
    security_account_form = (
        presenter._account_tree_presenter._security_account_form_presenter
    )
    filter_form = presenter._transactions_presenter.transaction_filter_form_presenter

    with qtbot.capture_exceptions() as exceptions:
        for account in presenter._record_keeper.security_accounts:
            security_account_form.show(account)
        filter_form.show_form()
        QApplication.processEvents()

    assert exceptions == []
    assert messages == []
    has_security_accounts = bool(presenter._record_keeper.security_accounts)
    assert filter_form._form.isVisible()
    assert security_account_form._view.isVisible() == has_security_accounts


def test_row_header_of_annual_cash_flow_report(
    load_file: Callable[[str], MainPresenter],
) -> None:
    """The row header is wide enough for "Average", which is longer than the years."""

    view = load_file("normal")._view
    view.signal_cash_flow_annual_report.emit()
    QApplication.processEvents()
    report = view.findChildren(CashFlowPeriodicReport)[0]
    header = not_none(report.tableView.verticalHeader())
    assert header.width() >= header.fontMetrics().horizontalAdvance("Average")


@pytest.mark.parametrize(
    ("signal", "method"),
    [
        (
            "signal_net_worth_accounts_report",
            "_set_account_tree_native_balance_column_visibility",
        ),
        (
            "signal_net_worth_asset_type_report",
            "_set_asset_tree_native_balance_column_visibility",
        ),
    ],
)
def test_expand_all_in_net_worth_report(
    monkeypatch: pytest.MonkeyPatch,
    load_file: Callable[[str], MainPresenter],
    signal: str,
    method: str,
) -> None:
    """Native balances are shown if an account in another currency is visible. This is
    checked once, not for each item of the tree."""

    calls: list[None] = []
    original = getattr(NetWorthReportPresenter, method)

    def update_column(presenter: NetWorthReportPresenter) -> None:
        calls.append(None)
        original(presenter)

    monkeypatch.setattr(NetWorthReportPresenter, method, update_column)
    view = load_file("normal")._view
    getattr(view, signal).emit()
    report = view.findChildren(TreeAndSunburstReport)[0]
    for action, is_hidden in (
        (report.actionExpand_All, False),
        (report.actionCollapse_All, True),
    ):
        calls.clear()
        action.trigger()
        assert report.treeView.isColumnHidden(1) == is_hidden
        assert len(calls) == 1


# Title, first headers, and the same columns of one row
REPORT_CONTENTS = {
    "signal_net_worth_accounts_report": (
        "Net Worth Report - Accounts",
        ["Name", "Native Balance", "Base Balance"],
        ["Bank", None, "11,116.00 CZK"],
    ),
    "signal_net_worth_asset_type_report": (
        "Net Worth Report - Asset Types",
        ["Name", "Native Balance", "Base Balance"],
        ["World", "96.00 EUR", "2,496.00 CZK"],
    ),
    "signal_net_worth_time_report": (
        "Net Worth Report - Time",
        ["Date", "Net Worth (CZK)"],
        ["05.03.2024", "13,612.00"],
    ),
    "signal_tag_monthly_report": (
        "Tag Report - Monthly",
        ["Jan 2024", "Feb 2024", "Mar 2024", "Average", "Σ Total"],
        ["-200.00", "0", "0", "-66.67", "Σ -200.00"],
    ),
    "signal_tag_annual_report": (
        "Tag Report - Annual",
        ["2024", "Average", "Σ Total"],
        ["-200.00", "-200.00", "Σ -200.00"],
    ),
    "signal_payee_monthly_report": (
        "Payee Report - Monthly",
        ["Jan 2024", "Feb 2024", "Mar 2024", "Average", "Σ Total"],
        ["Σ 9,600.00", "Σ 0.00", "Σ -260.00", "Σ 3,113.33", "Σ 9,340.00"],
    ),
    "signal_payee_annual_report": (
        "Payee Report - Annual",
        ["2024", "Average", "Σ Total"],
        ["-400.00", "-400.00", "Σ -400.00"],
    ),
    "signal_category_monthly_report": (
        "Category Report - Monthly",
        ["Category", "Jan 2024", "Feb 2024", "Mar 2024", "Average", "Σ Total"],
        ["Food", "-400.00", "0.00", "-260.00", "-220.00", "Σ -660.00"],
    ),
    "signal_category_annual_report": (
        "Category Report - Annual",
        ["Category", "2024", "Average", "Σ Total"],
        ["Salary", "10,000.00", "10,000.00", "Σ 10,000.00"],
    ),
    "signal_cash_flow_montly_report": (
        "Cash Flow Report - Monthly",
        ["Income", "Inward Transfers", "Refunds", "Initial Balances", "Total Inflow"],
        ["10,000.00", "0.00", "100.00", "2,500.00", "12,600.00"],
    ),
    "signal_cash_flow_annual_report": (
        "Cash Flow Report - Annual",
        ["Income", "Inward Transfers", "Refunds", "Initial Balances", "Total Inflow"],
        ["10,000.00", "0.00", "100.00", "2,500.00", "12,600.00"],
    ),
}


@pytest.mark.parametrize("signal", REPORT_CONTENTS)
def test_report_contents(
    load_file: Callable[[str], MainPresenter], signal: str
) -> None:
    """Each menu item opens its own report, with the right periods and amounts."""

    title, headers, row = REPORT_CONTENTS[signal]
    view = load_file("normal")._view

    getattr(view, signal).emit()

    report: Any = view.findChild(REPORTS[signal])
    is_tree = isinstance(report, (TreeAndSunburstReport, CategoryReport))
    model = (report.treeView if is_tree else report.tableView).model()
    assert report.windowTitle() == title
    assert get_headers(model)[: len(headers)] == headers
    assert row in [cells[: len(row)] for cells in get_rows(model)]


def test_total_cash_flow_report_contents(
    load_file: Callable[[str], MainPresenter],
) -> None:
    """The amounts add up from the transactions of the example data. The money sent to
    the other account and the shares are not a part of the cash flow."""

    view = load_file("normal")._view

    view.signal_cash_flow_total_report.emit()

    report: Any = view.findChild(CashFlowTotalReport)
    assert report.incomeAmountLabel.text() == "10,000.00 CZK"
    assert report.refundsAmountLabel.text() == "100.00 CZK"
    assert report.initialBalancesAmountLabel.text() == "2,500.00 CZK"
    assert report.inflowAmountLabel.text() == "12,600.00 CZK"
    assert report.outflowAmountLabel.text() == "-760.00 CZK"
    assert report.cashFlowAmountLabel.text() == "11,840.00 CZK"


@pytest.mark.parametrize(
    "signal", ["signal_net_worth_time_report", "signal_cash_flow_total_report"]
)
def test_reports_refuse_discarding_date_filter(
    qtbot: QtBot,
    load_file: Callable[[str], MainPresenter],
    messages: list[str],
    signal: str,
) -> None:
    """The end of the discarded period is not the end of the report."""

    presenter = load_file("normal")
    filter_presenter = (
        presenter._transactions_presenter.transaction_filter_form_presenter
    )
    start = datetime(1990, 1, 1, tzinfo=UTC)
    filter_presenter.transaction_filter.set_datetime_filter(
        start, start + timedelta(days=1), FilterMode.DISCARD
    )

    assert _open(qtbot, presenter._view, signal) == []

    (message,) = messages
    assert "mode=DISCARD is not supported" in message


def _get_view_of_report(report: Any) -> QAbstractItemView:
    return getattr(report, "treeView", None) or report.tableView


@pytest.mark.parametrize(
    ("signal", "later_signal"),
    [
        ("signal_net_worth_accounts_report", "signal_net_worth_time_report"),
        ("signal_net_worth_asset_type_report", "signal_net_worth_accounts_report"),
        ("signal_net_worth_time_report", "signal_net_worth_accounts_report"),
        ("signal_tag_monthly_report", "signal_tag_annual_report"),
        ("signal_category_monthly_report", "signal_category_annual_report"),
        ("signal_cash_flow_annual_report", "signal_cash_flow_total_report"),
    ],
)
def test_older_report_keeps_working(
    load_file: Callable[[str], MainPresenter], signal: str, later_signal: str
) -> None:
    """A report does not use the data of another one which was opened later."""

    presenter = load_file("normal")
    getattr(presenter._view, signal).emit()
    report: Any = presenter._view.findChild(REPORTS[signal])
    item_view = _get_view_of_report(report)
    model = not_none(item_view.model())
    rows = get_rows(model)

    getattr(presenter._view, later_signal).emit()

    assert get_rows(model) == rows
    if isinstance(item_view, QTreeView):
        item_view.collapseAll()
        item_view.expand(model.index(0, 0))
        item_view.collapse(model.index(0, 0))
    if hasattr(report, "searchLineEdit"):
        report.searchLineEdit.setText("no such text")
        assert model.rowCount() == 0
        report.searchLineEdit.clear()
    if hasattr(report, "signal_show_transactions"):
        table_presenter = (
            presenter._transactions_presenter.transaction_table_form_presenter
        )
        item_view.setCurrentIndex(model.index(0, 1))
        assert report.actionShow_Transactions.isEnabled()
        report.signal_show_transactions.emit()
        assert table_presenter._form.parent() is report
        assert table_presenter._model.rowCount() > 0


@pytest.mark.parametrize(
    ("signal", "later_signal"),
    [
        ("signal_tag_monthly_report", "signal_tag_annual_report"),
        ("signal_category_monthly_report", "signal_category_annual_report"),
    ],
)
def test_click_on_chart_of_older_report(
    load_file: Callable[[str], MainPresenter], signal: str, later_signal: str
) -> None:
    """The periods of a report do not have to exist in the one opened later."""

    presenter = load_file("normal")
    getattr(presenter._view, signal).emit()
    report: Any = presenter._view.findChild(REPORTS[signal])
    period = next(iter(report._expense_periodic_stats))
    stats = report._expense_periodic_stats[period][0]
    item = stats.category.path if "category" in signal else stats.attribute.name
    getattr(presenter._view, later_signal).emit()

    report.barTypeComboBox.setCurrentText("Expense")
    report.signal_bar_clicked.emit(period, item)

    form = presenter._transactions_presenter.transaction_table_form_presenter._form
    assert form.parent() is report
    assert form.windowTitle().endswith(f"{item}, {period}")


def test_click_on_pie_slice_without_transactions(
    load_file: Callable[[str], MainPresenter], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Nothing opens if a slice has no transactions, as in the bar chart."""

    presenter = load_file("normal")
    presenter._view.signal_tag_annual_report.emit()
    report_presenter = presenter._report_presenter._tag_presenter
    show = Mock()
    monkeypatch.setattr(report_presenter, "_show_transaction_table", show)

    report_presenter._pie_slice_clicked("Unknown")

    show.assert_not_called()
    report_presenter._report.close()


@pytest.mark.parametrize("name", ["exchange rate", "price"])
@pytest.mark.parametrize("answer", [False, True])
def test_move_data_point_to_used_date(
    load_file: Callable[[str], MainPresenter],
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    *,
    answer: bool,
) -> None:
    """A data point is moved to the date of another one only after the user agrees to
    lose the other one."""

    presenter = load_file("normal")
    dates = [datetime(2024, 1, day, tzinfo=UTC).date() for day in (1, 2, 3)]
    security = presenter._record_keeper.securities[0]
    exchange_rate = presenter._record_keeper.exchange_rates[0]
    for day in tuple(security.price_history):
        security.delete_price(day)
    for day in tuple(exchange_rate.rate_history):
        exchange_rate.delete_rate(day)
    for value, day in enumerate(dates[:2], start=1):
        security.set_price(day, CashAmount(value, security.currency))
        exchange_rate.set_rate(day, value)
    if name == "price":
        module, dialog_type = security_form_presenter, SetSecurityPriceDialog
        security_form = presenter._security_form_presenter
        security_form.show_form()
        security_form.view.securityTableView.selectRow(0)
        table = security_form.view.securityPriceTableView
        edit = security_form._run_edit_price_dialog
    else:
        module, dialog_type = currency_form_presenter, SetExchangeRateDialog
        currency_form = presenter._currency_form_presenter
        currency_form.show_form()
        currency_form.view.exchangeRateTable.selectRow(0)
        table = currency_form.view.exchangeRateHistoryTable
        edit = currency_form._run_edit_data_point_dialog
    questions = Mock(return_value=answer)
    monkeypatch.setattr(module, "ask_yes_no_question", questions)

    def move(new_date: Any) -> list[Any]:
        def confirm(dialog: Any) -> None:
            dialog.dateEdit.setDate(new_date)
            dialog.signal_ok.emit()

        monkeypatch.setattr(dialog_type, "exec", confirm)
        table.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        table.selectRow(0)
        edit()
        if name == "price":
            return sorted(security.price_history)
        return sorted(exchange_rate.rate_history)

    assert move(dates[1]) == (dates[1:2] if answer else dates[:2])
    questions.assert_called_once()
    assert "02.01.2024" in questions.call_args.args[1]
    expected = dates[2:] if answer else dates[1:]
    assert move(dates[2]) == expected
    questions.assert_called_once()  # not asked if the date is free
