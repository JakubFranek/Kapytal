from contextlib import contextmanager
lazy from collections.abc import Generator

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication, QDialog, QWidget
from src.views import icons
from src.views.ui_files.dialogs.Ui_busy_dialog import Ui_BusyDialog


class BusyDialog(QDialog, Ui_BusyDialog):
    """Can be closed only by calling close(), not by the user."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent=parent)
        self._is_closing = False
        self.setupUi(self)
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        if not isinstance(icons.hourglass, QIcon):
            raise TypeError("icons.hourglass is not a QIcon")
        self.iconLabel.setPixmap(icons.hourglass.pixmap(16, 16))

    def close(self) -> bool:
        self._is_closing = True
        try:
            return super().close()
        finally:
            self._is_closing = False

    def reject(self) -> None:
        # Qt calls this for close(), but also for Escape or Alt+F4
        if self._is_closing:
            super().reject()

    def set_progress_bar_range(self, minimum: int, maximum: int) -> None:
        self.progressBar.setRange(minimum, maximum)

    def set_value(self, value: int) -> None:
        self.progressBar.setValue(value)

    def set_upper_text(self, text: str) -> None:
        self.label.setText(text)

    def show_progress_bar(self, *, show: bool) -> None:
        self.progressBar.setVisible(show)

    def show_lower_text(self, *, show: bool) -> None:
        self.belowLabel.setVisible(show)

    def set_lower_text(self, text: str) -> None:
        self.belowLabel.setText(text)


def create_simple_busy_indicator(
    parent: QWidget, text: str, lower_text: str = ""
) -> BusyDialog:
    dialog = BusyDialog(parent)
    if lower_text:
        dialog.show_lower_text(show=True)
        dialog.set_lower_text(lower_text)
    else:
        dialog.show_lower_text(show=False)
    dialog.show_progress_bar(show=False)
    dialog.label.setText(text)
    dialog.setFixedSize(0, 0)
    return dialog


@contextmanager
def busy_indicator(parent: QWidget, text: str) -> Generator[BusyDialog]:
    """Shows a busy dialog until the end of the with block."""

    dialog = create_simple_busy_indicator(parent, text)
    dialog.open()
    QApplication.processEvents()
    try:
        yield dialog
    finally:
        dialog.close()


def create_multi_step_busy_indicator(
    parent: QWidget,
    text: str,
    steps: int,
    lower_text: str = "",
) -> BusyDialog:
    dialog = BusyDialog(parent)
    if lower_text:
        dialog.show_lower_text(show=True)
        dialog.set_lower_text(lower_text)
    else:
        dialog.show_lower_text(show=False)
    dialog.show_progress_bar(show=True)
    dialog.set_progress_bar_range(0, steps)
    dialog.label.setText(text)
    dialog.setFixedSize(0, 0)
    return dialog
