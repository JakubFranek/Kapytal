from datetime import datetime
from decimal import Decimal

import requests
from src.models.record_keeper import RecordKeeper
from src.models.user_settings import user_settings
from src.presenters.form import quotes_update_form_presenter
from src.presenters.form.quotes_update_form_presenter import QuotesUpdateFormPresenter
from src.views.forms.quotes_update_form import QuotesUpdateForm
lazy import pytest
lazy from pytestqt.qtbot import QtBot


def test_download_and_save_small_quotes(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Small quotes are saved with all their digits. When they were rounded to zero,
    saving the exchange rate raised an exception, which quits the app."""

    timestamp = int(
        datetime(2024, 1, 1, 12, tzinfo=user_settings.settings.time_zone).timestamp()
    )

    class FakeResponse:
        def raise_for_status(self) -> None:
            pass

        def json(self) -> object:
            quote = {"close": [0.0041234567]}
            result = {"timestamp": [timestamp], "indicators": {"quote": [quote]}}
            return {"chart": {"result": [result]}}

    monkeypatch.setattr(requests, "get", lambda *_, **__: FakeResponse())
    messages: list[str] = []
    monkeypatch.setattr(
        quotes_update_form_presenter,
        "show_info_box",
        lambda _, text, __: messages.append(text),
    )
    # asked when the form is closed at the end of the test if saving has failed
    monkeypatch.setattr(
        quotes_update_form_presenter, "ask_yes_no_question", lambda *_, **__: True
    )
    rk = RecordKeeper()
    rk.add_currency("JPY", 0)
    rk.add_currency("EUR", 2)
    rk.add_exchange_rate("JPY", "EUR")
    rk.add_security("Penny Stock", "PNNY", "Stock", "EUR", 0)
    view = QuotesUpdateForm()
    qtbot.add_widget(view)
    presenter = QuotesUpdateFormPresenter(view, rk)
    presenter.show_form()

    view.signal_select_all.emit()
    view.signal_download.emit()
    view.signal_save.emit()

    expected = Decimal("0.004123457")
    assert rk.exchange_rates[0].latest_rate == expected
    assert rk.securities[0].price.value_normalized == expected
    assert len(messages) == 1
