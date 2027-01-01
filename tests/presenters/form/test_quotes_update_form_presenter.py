from datetime import datetime
from decimal import Decimal
from unittest.mock import Mock

import pytest
import requests
from src.models.record_keeper import RecordKeeper
from src.models.user_settings import user_settings
from src.presenters.form import quotes_update_form_presenter
from src.presenters.form.quotes_update_form_presenter import QuotesUpdateFormPresenter
from src.views.constants import QuotesUpdateTableColumn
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
    monkeypatch.setattr(
        "src.presenters.utilities.handle_exception.display_error_message",
        lambda text, *_, **__: texts.append(text),
    )
    # asked when the form is closed at the end of the test if saving has failed
    monkeypatch.setattr(
        quotes_update_form_presenter, "ask_yes_no_question", lambda *_, **__: True
    )
    return texts


def _open_form(qtbot: QtBot, record_keeper: RecordKeeper) -> QuotesUpdateFormPresenter:
    view = QuotesUpdateForm()
    qtbot.add_widget(view)
    presenter = QuotesUpdateFormPresenter(view, record_keeper)
    presenter.show_form()
    view.signal_select_all.emit()
    return presenter


def _download_and_save_all(qtbot: QtBot, record_keeper: RecordKeeper) -> None:
    view = _open_form(qtbot, record_keeper)._view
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


def _create_record_keeper() -> RecordKeeper:
    rk = RecordKeeper()
    rk.add_currency("EUR", 2)
    rk.add_currency("USD", 2)
    rk.add_exchange_rate("EUR", "USD")
    rk.add_security("Apple", "AAPL", "Stock", "USD", 0)
    return rk


def _get_shown_texts(presenter: QuotesUpdateFormPresenter) -> list[str | None]:
    model = presenter._model
    return [
        model.data(model.index(row, QuotesUpdateTableColumn.LATEST_QUOTE))
        for row in range(model.rowCount())
    ]


def test_unexpected_error_during_download(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch, messages: list[str]
) -> None:
    """Without a connection all rows show an error, and there is one message."""

    def fail(*_: object, **__: object) -> None:
        raise requests.ConnectionError("no connection")

    monkeypatch.setattr(requests, "get", fail)
    presenter = _open_form(qtbot, _create_record_keeper())

    presenter._view.signal_download.emit()

    assert _get_shown_texts(presenter) == ["Error!", "Error!"]
    assert len(messages) == 1
    assert "EUR/USD" in messages[0]
    assert "AAPL" in messages[0]


def test_failed_download_drops_previous_quote(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch, messages: list[str]
) -> None:
    """A quote which is not shown any more cannot be saved."""

    presenter = _open_form(qtbot, _create_record_keeper())
    _set_response(monkeypatch, 1.5, "USD")
    presenter._view.signal_download.emit()
    assert presenter._view.saveQuotesPushButton.isEnabled()

    _set_response(monkeypatch, 0, "USD")
    presenter._view.signal_download.emit()

    assert _get_shown_texts(presenter) == ["Error!", "Error!"]
    assert len(messages) == 1
    assert presenter._quotes == {}
    assert not presenter._view.saveQuotesPushButton.isEnabled()


@pytest.mark.parametrize("close", [True, False])
def test_question_if_some_quotes_are_not_saved(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch, messages: list[str], *, close: bool
) -> None:
    """If only some of the downloaded quotes are saved, the user is asked before the
    form closes and drops the other ones."""

    _set_response(monkeypatch, 1.5, "USD")
    rk = _create_record_keeper()
    presenter = _open_form(qtbot, rk)
    view = presenter._view
    questions = Mock(return_value=close)
    monkeypatch.setattr(quotes_update_form_presenter, "ask_yes_no_question", questions)
    view.signal_download.emit()
    presenter._model.load_checked_items([rk.exchange_rates[0]])

    view.signal_save.emit()

    questions.assert_called_once()
    assert view.isHidden() == close
    assert len(messages) == 1
    assert rk.exchange_rates[0].latest_rate == Decimal("1.5")
    assert rk.securities[0].price_history == {}
    questions.return_value = True
    if not close:
        presenter._model.load_checked_items([rk.securities[0]])
        view.signal_save.emit()
        questions.assert_called_once()  # everything is saved now
        assert view.isHidden()
        assert rk.securities[0].price.value_normalized == Decimal("1.5")
