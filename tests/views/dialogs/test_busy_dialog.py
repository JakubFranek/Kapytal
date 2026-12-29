from pathlib import Path

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QWidget
from src.utilities import constants
from src.views import icons
from src.views.dialogs.busy_dialog import (
    BusyDialog,
    create_multi_step_busy_indicator,
    create_simple_busy_indicator,
)
lazy from pytestqt.qtbot import QtBot


@pytest.fixture
def parent(qtbot: QtBot) -> QWidget:
    constants.set_app_root_path(Path(__file__).resolve().parents[3])
    icons.setup()
    parent = QWidget()
    qtbot.add_widget(parent)
    parent.show()
    return parent


@pytest.fixture(params=["simple", "multi-step"])
def dialog(parent: QWidget, request: pytest.FixtureRequest) -> BusyDialog:
    dialog = (
        create_simple_busy_indicator(parent, "text")
        if request.param == "simple"
        else create_multi_step_busy_indicator(parent, "text", 100)
    )
    dialog.open()
    assert dialog.isVisible()
    return dialog


def test_escape_is_ignored(dialog: BusyDialog, qtbot: QtBot) -> None:
    """The user cannot close the dialog with Escape."""

    qtbot.keyClick(dialog, Qt.Key.Key_Escape)
    assert dialog.isVisible()


def test_close_request_of_window_manager_is_ignored(dialog: BusyDialog) -> None:
    """The user cannot close the dialog with e.g. Alt+F4."""

    window = dialog.windowHandle()
    assert window is not None
    window.close()  # e.g. Alt+F4
    assert dialog.isVisible()


def test_app_can_close_the_dialog(dialog: BusyDialog, qtbot: QtBot) -> None:
    """The app can close the dialog, and open and close it again."""

    with qtbot.waitSignal(dialog.finished):
        assert dialog.close()
    assert not dialog.isVisible()

    dialog.open()
    assert dialog.isVisible()
    assert dialog.close()
    assert not dialog.isVisible()
