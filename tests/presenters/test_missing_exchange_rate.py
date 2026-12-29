from datetime import datetime
from decimal import Decimal
from unittest.mock import Mock

import pytest
from PyQt6.QtCore import QModelIndex
from PyQt6.QtWidgets import QApplication
from src.models.model_objects.attributes import CategoryType
from src.models.model_objects.cash_objects import CashTransactionType
from src.models.record_keeper import RecordKeeper
from src.models.user_settings import user_settings
from src.presenters.main_presenter import MainPresenter
from src.presenters.utilities import handle_exception
from src.views.dialogs.busy_dialog import BusyDialog
from src.views.main_view import MainView
lazy from pytestqt.qtbot import QtBot

REPORT_SIGNALS = [
    "signal_net_worth_accounts_report",
    "signal_net_worth_asset_type_report",
    "signal_net_worth_time_report",
    "signal_tag_monthly_report",
    "signal_tag_annual_report",
    "signal_payee_monthly_report",
    "signal_payee_annual_report",
    "signal_category_monthly_report",
    "signal_category_annual_report",
    "signal_cash_flow_montly_report",
    "signal_cash_flow_annual_report",
    "signal_cash_flow_total_report",
]
FORMS = ["payee", "tag", "category"]


@pytest.fixture
def display_error(monkeypatch: pytest.MonkeyPatch) -> Mock:
    mock = Mock()
    monkeypatch.setattr(handle_exception, "display_error_message", mock)
    return mock


@pytest.fixture
def presenter(qtbot: QtBot, monkeypatch: pytest.MonkeyPatch) -> MainPresenter:
    """Has an expense in EUR, but no exchange rate to CZK, the base currency."""

    record_keeper = RecordKeeper()
    record_keeper.add_currency("CZK", 2)
    record_keeper.add_currency("EUR", 2)
    record_keeper.add_cash_account("Account", "EUR", 100, "")
    record_keeper.add_category("Category", CategoryType.EXPENSE)
    record_keeper.add_cash_transaction(
        "",
        datetime.now(user_settings.settings.time_zone),
        CashTransactionType.EXPENSE,
        "Account",
        "Payee",
        [("Category", Decimal(10))],
        [("Tag", Decimal(10))],
    )

    view = MainView()
    qtbot.add_widget(view)
    monkeypatch.setattr(view, "confirm_close", lambda: True)  # closed after the test
    presenter = MainPresenter(view, Mock())
    view.show()
    presenter.show_welcome_dialog()  # closed by loading the data
    presenter._load_record_keeper(record_keeper)
    return presenter


def _assert_error_displayed(display_error: Mock) -> None:
    display_error.assert_called_once()
    text = display_error.call_args.args[0]
    assert "ConversionFactorNotFoundError" in text
    assert "EUR" in text
    assert "CZK" in text
    assert not any(
        isinstance(widget, BusyDialog) and widget.isVisible()
        for widget in QApplication.topLevelWidgets()
    )


@pytest.mark.parametrize("signal", REPORT_SIGNALS)
def test_report_shows_error(
    presenter: MainPresenter, display_error: Mock, signal: str
) -> None:
    """An exception leaving the presenter would quit the app without saving."""

    getattr(presenter._view, signal).emit()

    _assert_error_displayed(display_error)


@pytest.mark.parametrize("name", FORMS)
def test_form_shows_error_and_opens_later(
    presenter: MainPresenter, display_error: Mock, name: str
) -> None:
    """The form stays closed until its data can be calculated. The failed attempt must
    not leave the model in an unfinished reset."""

    form_presenter = getattr(presenter, f"_{name}_form_presenter")
    form = form_presenter._view
    model = (
        form_presenter._model_expense if name == "category" else form_presenter._model
    )
    about_to_reset, reset = Mock(), Mock()
    model.modelAboutToBeReset.connect(about_to_reset)
    model.modelReset.connect(reset)
    signal = getattr(presenter._view, f"signal_open_{name}_form")

    signal.emit()

    _assert_error_displayed(display_error)
    assert not form.isVisible()
    assert about_to_reset.call_count == reset.call_count

    display_error.reset_mock()
    presenter._record_keeper.add_exchange_rate("EUR", "CZK")
    exchange_rate = presenter._record_keeper.exchange_rates[0]
    exchange_rate.set_rate(datetime.now(user_settings.settings.time_zone).date(), 25)
    signal.emit()

    display_error.assert_not_called()
    assert form.isVisible()
    assert model.rowCount(QModelIndex()) == 1
