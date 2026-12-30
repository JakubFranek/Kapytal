from datetime import datetime
from decimal import Decimal

import pytest
import requests
from src.models.record_keeper import RecordKeeper
from src.models.user_settings import user_settings
from src.presenters.form import quotes_update_form_presenter
from src.presenters.form.quotes_update_form_presenter import QuotesUpdateFormPresenter
from src.views.forms.quotes_update_form import QuotesUpdateForm
lazy from pytestqt.qtbot import QtBot


def _set_response(
    monkeypatch: pytest.MonkeyPatch, close: float, currency: str | None
) -> None:
    """Replaces the download."""

    timestamp = int(
        datetime(2024, 1, 1, 12, tzinfo=user_settings.settings.time_zone).timestamp()
    )

    class FakeResponse:
        def raise_for_status(self) -> None:
            pass

        def json(self) -> object:
            result = {
                "meta": {"currency": currency},
                "timestamp": [timestamp],
                "indicators": {"quote": [{"close": [close]}]},
            }
            return {"chart": {"result": [result]}}

    monkeypatch.setattr(requests, "get", lambda *_, **__: FakeResponse())


@pytest.fixture
def messages(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Collects the texts of message boxes, which would block the test."""

    texts: list[str] = []
    monkeypatch.setattr(
        quotes_update_form_presenter,
        "show_info_box",
        lambda _, text, __: texts.append(text),
    )
    monkeypatch.setattr(
        quotes_update_form_presenter, "display_error_message", texts.append
    )
    # asked when the form is closed at the end of the test if saving has failed
    monkeypatch.setattr(
        quotes_update_form_presenter, "ask_yes_no_question", lambda *_, **__: True
    )
    return texts


def _download_and_save_all(qtbot: QtBot, record_keeper: RecordKeeper) -> None:
    view = QuotesUpdateForm()
    qtbot.add_widget(view)
    presenter = QuotesUpdateFormPresenter(view, record_keeper)
    presenter.show_form()
    view.signal_select_all.emit()
    view.signal_download.emit()
    view.signal_save.emit()


def test_download_and_save_small_quotes(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch, messages: list[str]
) -> None:
    """Small quotes are saved with all their digits. When they were rounded to zero,
    saving the exchange rate raised an exception, which quits the app."""

    _set_response(monkeypatch, 0.0041234567, "EUR")
    rk = RecordKeeper()
    rk.add_currency("JPY", 0)
    rk.add_currency("EUR", 2)
    rk.add_exchange_rate("JPY", "EUR")
    rk.add_security("Penny Stock", "PNNY", "Stock", "EUR", 0)

    _download_and_save_all(qtbot, rk)

    expected = Decimal("0.004123457")
    assert rk.exchange_rates[0].latest_rate == expected
    assert rk.securities[0].price.value_normalized == expected
    assert len(messages) == 1


@pytest.mark.parametrize(
    ("currency", "price"), [("GBP", 126.5), ("GBp", 1.265), ("USD", None), (None, None)]
)
def test_download_quote_in_another_currency(
    qtbot: QtBot,
    monkeypatch: pytest.MonkeyPatch,
    messages: list[str],
    currency: str | None,
    price: float | None,
) -> None:
    """The symbol can belong to a listing in another currency. Its price must not be
    saved, and the user is told why."""

    _set_response(monkeypatch, 126.5, currency)
    rk = RecordKeeper()
    rk.add_currency("GBP", 2)
    rk.add_security("Vodafone", "VOD.L", "Stock", "GBP", 0)

    _download_and_save_all(qtbot, rk)

    if price is None:
        assert rk.securities[0].price_history == {}
        assert "VOD.L" in messages[0]
        assert f"{currency or 'an unknown currency'}, not in GBP" in messages[0]
    else:
        assert rk.securities[0].price.value_normalized == Decimal(str(price))
        assert len(messages) == 1
