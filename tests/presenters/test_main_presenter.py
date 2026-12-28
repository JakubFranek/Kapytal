from unittest.mock import Mock
lazy from pathlib import Path

import pytest
from src.presenters import file_presenter
from src.presenters.main_presenter import MainPresenter
from src.utilities import constants
from src.views.main_view import MainView
lazy from pytestqt.qtbot import QtBot


@pytest.fixture
def presenter(qtbot: QtBot, monkeypatch: pytest.MonkeyPatch) -> MainPresenter:
    monkeypatch.setattr(file_presenter, "handle_exception", Mock())
    monkeypatch.setattr(file_presenter, "display_error_message", Mock())
    view = MainView()
    qtbot.add_widget(view)
    monkeypatch.setattr(view, "confirm_close", lambda: True)  # closed after the test
    presenter = MainPresenter(view, Mock())
    view.show()
    presenter.show_welcome_dialog()
    return presenter


def _load(presenter: MainPresenter, qtbot: QtBot, path: Path) -> None:
    presenter._load_file(path)
    qtbot.waitUntil(lambda: not presenter._file_presenter._busy_indicator.isVisible())


def test_welcome_dialog_stays_open_after_failed_load(
    presenter: MainPresenter, qtbot: QtBot, tmp_path: Path
) -> None:
    """The user can choose another file after a failed load."""

    (tmp_path / "broken.json").write_text("{")

    _load(presenter, qtbot, tmp_path / "broken.json")

    assert presenter._welcome_dialog.isVisible()
    assert not presenter._view.isEnabled()


def test_welcome_dialog_closes_after_load(
    presenter: MainPresenter, qtbot: QtBot
) -> None:
    """The main window can be used after a successful load."""

    _load(presenter, qtbot, constants.demo_basic_file_path)

    assert not presenter._welcome_dialog.isVisible()
    assert presenter._view.isEnabled()
    assert len(presenter._record_keeper.transactions) > 0
