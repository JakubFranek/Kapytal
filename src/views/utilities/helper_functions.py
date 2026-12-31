import logging
from decimal import Decimal

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QDateTimeEdit, QDoubleSpinBox, QTableView
from src.utilities.not_none import not_none
from src.utilities.number_utils import get_decimal_exponent
lazy from PyQt6.QtGui import QKeyEvent, QWheelEvent

_qdatetimeedit_original_key_press_event = QDateTimeEdit.keyPressEvent
_qdatetimeedit_original_wheel_event = QDateTimeEdit.wheelEvent
_qdoublespinbox_original_text_from_value = QDoubleSpinBox.textFromValue


def calculate_table_width(table: QTableView) -> int:
    return (
        not_none(table.horizontalHeader()).length()
        + not_none(table.verticalHeader()).width()
    )


def get_spinbox_value_as_decimal(spinbox: QDoubleSpinBox) -> Decimal:
    """Returns the number shown in the box, whatever the number format is. Does not call
    interpretText(), as this would disturb a user who is still typing.

    The box stores a float. repr() gives the shortest number which leads to this float,
    so 1.1 with 18 decimals is not read as 1.100000000000000089."""

    return Decimal(_format_float(spinbox.value(), spinbox.decimals()))


def _format_float(value: float, decimals: int) -> str:
    return f"{Decimal(repr(value)):.{decimals}f}"


def exact_textFromValue(self: QDoubleSpinBox, value: float) -> str:
    """Shows the same digits as get_spinbox_value_as_decimal() reads. The separators
    are left as Qt writes them."""

    text = _qdoublespinbox_original_text_from_value(self, value)
    digits = [char for char in _format_float(value, self.decimals()) if char.isdigit()]
    if len(digits) != sum(char.isdigit() for char in text):
        return text
    remaining_digits = iter(digits)
    return "".join(next(remaining_digits) if c.isdigit() else c for c in text)


def set_spinbox_value(spinbox: QDoubleSpinBox, value: Decimal, decimals: int) -> None:
    """Shows at least this number of decimals, and more if the value has more of them.
    It would be rounded otherwise."""

    spinbox.setDecimals(max(decimals, get_decimal_exponent(value.normalize())))
    spinbox.setValue(float(value))


def get_optional_decimal(spinbox: QDoubleSpinBox) -> Decimal | None:
    """Returns None if the special value text ("Keep current values") is shown."""

    special_text = spinbox.specialValueText()
    if special_text and spinbox.text() == special_text:
        return None
    return get_spinbox_value_as_decimal(spinbox)


def convert_datetime_format_to_qt(datetime_format: str) -> str:
    """Converts Python datetime.strftime format string
    to a QDateTimeEdit format string. Returns "yyyy-MM-dd" if Qt has no such format."""

    original_format = datetime_format

    datetime_format = datetime_format.replace("%Y", "yyyy")
    datetime_format = datetime_format.replace("%y", "yy")
    datetime_format = datetime_format.replace("%b", "MMM")
    datetime_format = datetime_format.replace("%B", "MMMM")
    datetime_format = datetime_format.replace("%m", "MM")
    datetime_format = datetime_format.replace("%a", "ddd")
    datetime_format = datetime_format.replace("%A", "dddd")
    datetime_format = datetime_format.replace("%d", "dd")
    datetime_format = datetime_format.replace("%H", "hh")
    datetime_format = datetime_format.replace("%I", "hh")
    datetime_format = datetime_format.replace("%M", "mm")
    datetime_format = datetime_format.replace("%S", "ss")
    datetime_format = datetime_format.replace("%p", "ap")

    if "%" in datetime_format:
        logging.warning(f"Qt cannot show the datetime format '{original_format}'")
        return "yyyy-MM-dd"
    return datetime_format


def overflowing_keyPressEvent(self: QDateTimeEdit, event: QKeyEvent | None) -> None:
    key = not_none(event).key()
    steps = 1 if key == Qt.Key.Key_Up else -1 if key == Qt.Key.Key_Down else 0
    if steps and _overflow_step(self, steps):
        return None
    return _qdatetimeedit_original_key_press_event(self, event)


def overflowing_wheelEvent(self: QDateTimeEdit, event: QWheelEvent | None) -> None:
    delta = not_none(event).angleDelta().y()
    steps = 1 if delta > 0 else -1 if delta < 0 else 0
    if steps and _overflow_step(self, steps):
        return None
    return _qdatetimeedit_original_wheel_event(self, event)


def _overflow_step(self: QDateTimeEdit, steps: int) -> bool:
    """Apply overflow step; return True if handled."""
    section = self.currentSection()
    dt = self.dateTime()
    if section == QDateTimeEdit.Section.DaySection:
        self.setDateTime(dt.addDays(steps))
        return True
    if section == QDateTimeEdit.Section.MonthSection:
        self.setDateTime(dt.addMonths(steps))
        return True
    if section == QDateTimeEdit.Section.YearSection:
        self.setDateTime(dt.addYears(steps))
        return True
    return False
