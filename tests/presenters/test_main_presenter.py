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


@pytest.mark.parametrize(
    ("sender", "signal"),
    [
        ("_view", "signal_open_basic_demo"),
        ("_view", "signal_open_mortgage_demo"),
        ("_view", "signal_open_category_template_en"),
        ("_view", "signal_open_category_template_cz"),
        ("_welcome_dialog", "signal_open_demo_basic"),
        ("_welcome_dialog", "signal_open_demo_mortgage"),
        ("_welcome_dialog", "signal_open_template_category_en"),
        ("_welcome_dialog", "signal_open_template_category_cz"),
    ],
)
def test_demos_and_templates_have_no_save_path(
    presenter: MainPresenter, qtbot: QtBot, sender: str, signal: str
) -> None:
    """Ctrl+S must not write the user's data to a demo or template."""

    getattr(getattr(presenter, sender), signal).emit()
    qtbot.waitUntil(lambda: not presenter._file_presenter._busy_indicator.isVisible())

    assert len(presenter._record_keeper.categories) > 0
    assert not presenter._view.actionSave.isEnabled()
    assert presenter._file_presenter.recent_file_paths == ()


def test_most_recent_file_is_missing(presenter: MainPresenter, tmp_path: Path) -> None:
    """The welcome dialog then offers the next recent file."""

    (tmp_path / "a.json").write_text("{}")
    for name in ("a.json", "missing.json"):
        presenter._file_presenter._add_recent_path(tmp_path / name)
    presenter.show_welcome_dialog()
    button = presenter._welcome_dialog.openRecentFilePushButton
    assert button.toolTip() == str(tmp_path / "missing.json")

    button.click()

    assert presenter._welcome_dialog.isVisible()
    assert button.toolTip() == str(tmp_path / "a.json")


def test_save_and_quit_asks_only_once(
    presenter: MainPresenter,
    qtbot: QtBot,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """A user who chose to save before quitting has already confirmed quitting."""

    view = presenter._view
    presenter._file_presenter._current_file_path = tmp_path / "file.json"
    presenter._data_changed()
    confirm_close = Mock(return_value=True)
    monkeypatch.setattr(view, "confirm_close", confirm_close)
    monkeypatch.setattr(view, "ask_save_before_close", lambda: True)
    quit_ = Mock()
    monkeypatch.setattr(presenter._app, "quit", quit_)

    view.close()
    qtbot.waitUntil(lambda: quit_.called)

    assert (tmp_path / "file.json").exists()
    confirm_close.assert_not_called()


@pytest.mark.parametrize("confirmed", [True, False])
def test_main_window_closes_only_when_confirmed(
    presenter: MainPresenter, monkeypatch: pytest.MonkeyPatch, *, confirmed: bool
) -> None:
    """The user is asked once, then the window must not refuse to close."""

    view = presenter._view
    confirm_close = Mock(return_value=confirmed)
    monkeypatch.setattr(view, "confirm_close", confirm_close)
    closed: list[bool] = []  # quit() asks all windows to close
    monkeypatch.setattr(presenter._app, "quit", lambda: closed.append(view.close()))

    view.signal_exit.emit()

    assert closed == ([True] if confirmed else [])
    confirm_close.assert_called_once()
    confirm_close.return_value = True  # closed after the test


def test_main_window_is_closed_before_the_app_exits(
    presenter: MainPresenter, qtbot: QtBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PyQt deletes the remaining objects in no fixed order when Python exits. If the
    window is still open, this can crash the app."""

    view = presenter._view
    closed: list[bool] = []  # quit() asks all windows to close
    monkeypatch.setattr(presenter._app, "quit", lambda: closed.append(view.close()))

    view.close()  # like the X button and File > Quit
    qtbot.waitUntil(lambda: len(closed) > 0)

    assert closed == [True]
    assert not view.isVisible()


def test_quit_refused_by_another_window(
    presenter: MainPresenter, qtbot: QtBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The next attempt to quit asks again, as there may be new unsaved changes."""

    confirm_close = Mock(return_value=True)
    monkeypatch.setattr(presenter._view, "confirm_close", confirm_close)
    monkeypatch.setattr(presenter._app, "quit", Mock())  # does nothing if refused

    for count in (1, 2):
        presenter._view.close()
        qtbot.waitUntil(lambda count=count: confirm_close.call_count == count)
