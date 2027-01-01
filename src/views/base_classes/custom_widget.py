import logging

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QWidget
from src.utilities.not_none import not_none
lazy from PyQt6.QtGui import QCloseEvent, QKeyEvent


class CustomWidget(QWidget):
    """Can be closed by via ESC key."""

    signal_widget_closed = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        # the stubs of PyQt6 do not allow None as the parent
        if parent is None:
            super().__init__()
        else:
            super().__init__(parent)

    def keyPressEvent(self, event: QKeyEvent | None) -> None:
        if not_none(event).key() == Qt.Key.Key_Escape:
            self.close()
        return super().keyPressEvent(event)

    def closeEvent(self, event: QCloseEvent | None) -> None:
        logging.debug(f"Closing {self.__class__.__name__}")
        super().closeEvent(event)
        self.signal_widget_closed.emit()

    def show_form(self) -> None:
        logging.debug(f"Showing {self.__class__.__name__}")
        self.show()
