import locale
from datetime import datetime
from decimal import Decimal

import pytest
from main import get_qt_locale
from PyQt6.QtCore import QDateTime, QLocale, Qt
from PyQt6.QtWidgets import QDoubleSpinBox
from src.models.user_settings import user_settings
from src.models.user_settings.user_settings_class import (
    NumberFormat,
    get_locale_codes_for_number_format,
)
from src.views.main_view import MainView
from src.views.utilities.helper_functions import (
    convert_datetime_format_to_qt,
    get_optional_decimal,
    get_spinbox_value_as_decimal,
)
lazy from pytestqt.qtbot import QtBot


@pytest.mark.parametrize("number_format", NumberFormat)
def test_read_amount_in_every_number_format(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch, number_format: NumberFormat
) -> None:
    """All amounts in the app are read in this way. The result must not depend on the
    separators in the text of the spin box."""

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


@pytest.mark.parametrize("language", ["en_US", "cs_CZ", "de_DE", "C"])
def test_box_shows_the_number_which_is_read(qtbot: QtBot, language: str) -> None:
    """A box stores a float, which is exact for about 15 digits. The noise after these
    digits must not be shown, for example 1.100000000000000089 instead of 1.1."""

    MainView()  # prepares the boxes
    spinbox = QDoubleSpinBox()
    qtbot.add_widget(spinbox)
    qt_locale = QLocale(language)
    spinbox.setLocale(qt_locale)
    spinbox.setRange(-1e16, 1e16)
    spinbox.setGroupSeparatorShown(True)
    for number, decimals in (
        ("1.1", 18),
        ("0", 18),
        ("0.000000000000000001", 18),
        ("-1234567.89", 14),
        ("123456789.123", 18),
        ("1234567.89", 2),
        ("999.995", 3),
        ("1234", 0),
    ):
        spinbox.setDecimals(decimals)
        spinbox.setValue(float(number))

        text = spinbox.text().replace(qt_locale.groupSeparator(), "")
        text = text.replace(qt_locale.decimalPoint(), ".")
        assert text == f"{Decimal(number):.{decimals}f}"
        assert get_spinbox_value_as_decimal(spinbox) == Decimal(number)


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


@pytest.mark.parametrize(
    ("datetime_format", "expected"),
    [
        ("%d.%m.%Y", "05.02.2024"),
        ("%Y-%m-%d %H:%M:%S", "2024-02-05 15:04:06"),
        ("%d %b %y, %I:%M %p", "05 Feb 24, 03:04 PM"),
        ("%A %d %B %Y", "Monday 05 February 2024"),
        ("%a %d.%m.", "Mon 05.02."),
        ("%j/%Y", "2024-02-05"),
        ("%x", "2024-02-05"),
        ("%d.%m.%%", "2024-02-05"),
    ],
)
def test_convert_datetime_format_to_qt(datetime_format: str, expected: str) -> None:
    """Qt shows the same text as Python. A format which Qt does not know is replaced
    with a date that can be read, because Qt would show its codes literally."""

    qt_format = convert_datetime_format_to_qt(datetime_format)

    date_time = QDateTime(datetime(2024, 2, 5, 15, 4, 6))  # noqa: DTZ001
    shown = QLocale(QLocale.Language.English).toString(date_time, qt_format)
    assert shown.replace("pm", "PM") == expected
