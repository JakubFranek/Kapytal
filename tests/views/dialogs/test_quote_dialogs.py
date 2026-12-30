from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from src.models.user_settings import user_settings
from src.views.dialogs.set_exchange_rate_dialog import SetExchangeRateDialog
from src.views.dialogs.set_security_price_dialog import SetSecurityPriceDialog
lazy from pytestqt.qtbot import QtBot

TODAY = date(2026, 1, 1)


def _create_dialog(qtbot: QtBot, type_: Any, value: str, *, edit: bool) -> Any:
    if type_ is SetExchangeRateDialog:
        arguments = {"exchange_rate": "EUR/CZK"}
    else:
        arguments = {"security_name": "World", "currency_code": "EUR"}
    dialog = type_(
        date_=TODAY,
        max_date=TODAY,
        value=Decimal(value),
        parent=None,
        edit=edit,
        **arguments,
    )
    qtbot.add_widget(dialog)
    return dialog


@pytest.mark.parametrize("type_", [SetExchangeRateDialog, SetSecurityPriceDialog])
@pytest.mark.parametrize(
    "value", ["20", "1E+2", "0.0412345", "0.000000000012", "1.1", "0"]
)
def test_edited_quote_is_not_rounded(qtbot: QtBot, type_: Any, value: str) -> None:
    """A quote may have more decimals than the settings, for example if it was
    downloaded. OK must not overwrite it with a rounded number."""

    dialog = _create_dialog(qtbot, type_, value, edit=True)

    assert dialog.value == Decimal(value)


def test_decimals_of_quotes(qtbot: QtBot, monkeypatch: pytest.MonkeyPatch) -> None:
    """New exchange rates have the number of decimals from the settings. New prices have
    at least nine, because that setting is meant for transactions."""

    settings = user_settings.settings
    monkeypatch.setattr(settings, "_exchange_rate_decimals", 6)
    monkeypatch.setattr(settings, "_amount_per_share_decimals", 4)
    for edit in (True, False):
        dialog = _create_dialog(qtbot, SetExchangeRateDialog, "1.5", edit=edit)
        assert dialog.exchangeRateDoubleSpinBox.decimals() == 6
        dialog = _create_dialog(qtbot, SetSecurityPriceDialog, "1.5", edit=edit)
        assert dialog.priceDoubleSpinBox.decimals() == 9

    monkeypatch.setattr(settings, "_amount_per_share_decimals", 12)
    dialog = _create_dialog(qtbot, SetSecurityPriceDialog, "1.5", edit=False)
    assert dialog.priceDoubleSpinBox.decimals() == 12
