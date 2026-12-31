import re
from pathlib import Path
from unittest.mock import Mock

import pytest
from PyQt6.QtCore import QTimer
from src.utilities import constants
from src.utilities.general import get_exception_display_info
from src.views import icons
from src.views.main_view import MainView
from src.views.utilities import handle_exception
lazy from PyQt6.QtWidgets import QApplication
lazy from pytestqt.qtbot import QtBot


@pytest.fixture
def error_message(monkeypatch: pytest.MonkeyPatch) -> Mock:
    error_message = Mock()
    monkeypatch.setattr(handle_exception, "display_error_message", error_message)
    return error_message


def _get_exception(text: str) -> ValueError:
    with pytest.raises(ValueError, match=re.escape(text)) as exception_info:
        raise ValueError(text)
    return exception_info.value


def _handle_uncaught_exception(exception: Exception) -> None:
    assert exception.__traceback__ is not None
    handle_exception.handle_uncaught_exception(
        type(exception), exception, exception.__traceback__
    )


@pytest.mark.usefixtures("error_message")
def test_uncaught_exception_quits_without_questions(
    qtbot: QtBot, qapp: QApplication
) -> None:
    """The app must quit even though the main window refuses to close, and must not
    offer saving data that may be damaged."""

    constants.set_app_root_path(Path(__file__).resolve().parents[3])
    icons.setup()
    view = MainView()
    qtbot.add_widget(view)
    view.show()
    questions: list[str] = []
    view.signal_exit.connect(lambda: questions.append("Quit?"))
    exit_codes: list[object] = []

    def fail() -> None:
        with pytest.raises(SystemExit) as exit_info:
            _handle_uncaught_exception(_get_exception("text"))
        exit_codes.append(exit_info.value.code)

    QTimer.singleShot(0, fail)
    timeout = QTimer(view)
    timeout.timeout.connect(lambda: qapp.exit(99))
    timeout.start(1000)

    assert qapp.exec() == 1
    timeout.stop()
    assert exit_codes == [1]
    assert questions == []


@pytest.mark.usefixtures("qapp")
def test_exception_text_is_escaped(error_message: Mock) -> None:
    """Text such as <class 'str'> must not disappear as an unknown HTML tag."""

    exception = _get_exception("Expected <int> & got <str>")
    escaped_text = "Expected &lt;int&gt; &amp; got &lt;str&gt;"

    with pytest.raises(SystemExit):
        _handle_uncaught_exception(exception)
    assert escaped_text in error_message.call_args.kwargs["text"]

    display_info = get_exception_display_info(exception)
    assert escaped_text in display_info[0]


@pytest.mark.usefixtures("qapp")
def test_exception_without_traceback_is_shown(
    error_message: Mock, caplog: pytest.LogCaptureFixture
) -> None:
    """PyQt raises such an exception if an overridden method returns a wrong type."""

    exception = TypeError("invalid result from rowCount()")

    with pytest.raises(SystemExit):
        handle_exception.handle_uncaught_exception(TypeError, exception, None)

    text = error_message.call_args.kwargs["text"]
    assert "invalid result from rowCount()" in text
    assert "Uncaught exception" in caplog.text
