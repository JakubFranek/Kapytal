import locale
from decimal import Decimal

import pytest
from main import get_qt_locale
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QDoubleSpinBox
from src.models.user_settings import user_settings
from src.models.user_settings.user_settings_class import (
    NumberFormat,
    get_locale_codes_for_number_format,
)
from src.views.utilities.helper_functions import (
    get_optional_decimal,
    get_spinbox_value_as_decimal,
)
lazy from pytestqt.qtbot import QtBot


@pytest.mark.parametrize(
    "number_format",
    [
        pytest.param(
            number_format,
            marks=pytest.mark.xfail(strict=True, reason="05-L15")
            if number_format == NumberFormat.SEP_NONE_DECIMAL_POINT
            else (),
        )
        for number_format in NumberFormat
    ],
)
def test_read_amount_in_every_number_format(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch, number_format: NumberFormat
) -> None:
    """Qt writes the text of a spin box and Python reads it, so both must use the same
    separators. All amounts in the app are read in this way."""

    monkeypatch.setattr(user_settings.settings, "_number_format", number_format)
    qt_locale = get_qt_locale()
    codes = get_locale_codes_for_number_format(number_format)
    if locale.setlocale(locale.LC_NUMERIC) not in codes:
        pytest.skip("No locale for this number format is installed.")

    spinbox = QDoubleSpinBox()
    qtbot.add_widget(spinbox)
    spinbox.setLocale(qt_locale)
    spinbox.setGroupSeparatorShown(True)
    spinbox.setMaximum(10_000_000)
    for value in ("0.05", "999.99", "1234.5", "1234567.89"):
        spinbox.setValue(float(value))
        assert get_spinbox_value_as_decimal(spinbox) == Decimal(value)


def test_reading_an_amount_does_not_disturb_typing(qtbot: QtBot) -> None:
    """Dialogs read their amounts after every typed character. This must not change the
    text or move the cursor."""

    spinbox = QDoubleSpinBox()
    qtbot.add_widget(spinbox)
    spinbox.setGroupSeparatorShown(True)
    spinbox.setMaximum(10_000_000)
    amounts: list[Decimal] = []
    spinbox.valueChanged.connect(
        lambda: amounts.append(get_spinbox_value_as_decimal(spinbox))
    )

    spinbox.selectAll()
    qtbot.keyClicks(spinbox, "1234.5")

    assert amounts == [Decimal(text) for text in ("1", "12", "123", "1234", "1234.5")]


def test_read_amount_while_the_box_is_empty(qtbot: QtBot) -> None:
    """The last number counts until a new one is typed. Qt restores it when the user
    leaves the box."""

    spinbox = QDoubleSpinBox()
    qtbot.add_widget(spinbox)
    spinbox.setValue(12.5)

    spinbox.selectAll()
    qtbot.keyClick(spinbox, Qt.Key.Key_Delete)

    assert spinbox.cleanText() == ""
    assert get_spinbox_value_as_decimal(spinbox) == Decimal("12.5")


def test_special_value_is_not_a_number(qtbot: QtBot) -> None:
    """At its minimum, a spin box can show a text instead of the number."""

    spinbox = QDoubleSpinBox()
    qtbot.add_widget(spinbox)
    spinbox.setSuffix(" CZK")
    assert get_optional_decimal(spinbox) == 0
    spinbox.setSpecialValueText("Keep current values")
    assert get_optional_decimal(spinbox) is None
    spinbox.setValue(1.5)
    assert get_optional_decimal(spinbox) == Decimal("1.5")
