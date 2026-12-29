from contextlib import contextmanager
lazy from collections.abc import Generator

from src.presenters.utilities.handle_exception import handle_exception
from src.views.dialogs.busy_dialog import busy_indicator
lazy from PyQt6.QtWidgets import QWidget
lazy from src.views.dialogs.busy_dialog import BusyDialog


@contextmanager
def preparing_report(parent: QWidget) -> Generator[BusyDialog]:
    """Shows a busy dialog during the with block. Exceptions raised in the block are
    displayed and not passed on, because they would quit the app."""

    with busy_indicator(parent, "Preparing report, please wait...") as dialog:
        try:
            yield dialog
        except Exception as exception:
            handle_exception(exception)
