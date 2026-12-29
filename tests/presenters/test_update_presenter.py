import json
from unittest.mock import Mock

import pytest
import requests
from src.presenters import update_presenter
from src.presenters.update_presenter import UpdatePresenter
from src.views.main_view import MainView
lazy from pytestqt.qtbot import QtBot


class Dialogs:
    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.error = Mock()
        self.info = Mock()
        self.question = Mock(return_value=False)
        monkeypatch.setattr(update_presenter, "display_error_message", self.error)
        monkeypatch.setattr(update_presenter, "show_info_box", self.info)
        monkeypatch.setattr(update_presenter, "ask_yes_no_question", self.question)

    @property
    def call_counts(self) -> tuple[int, int, int]:
        return self.error.call_count, self.info.call_count, self.question.call_count


@pytest.fixture
def dialogs(monkeypatch: pytest.MonkeyPatch) -> Dialogs:
    return Dialogs(monkeypatch)


@pytest.fixture
def presenter(qtbot: QtBot) -> UpdatePresenter:
    view = MainView()
    qtbot.add_widget(view)
    return UpdatePresenter(view)


def _get_response(content: str, status_code: int = 200) -> requests.Response:
    response = requests.Response()
    response.status_code = status_code
    response._content = content.encode()
    return response


def _get_release(name: str | None) -> str:
    release = {"name": name, "prerelease": False, "html_url": "https://example.com"}
    return json.dumps([release])


@pytest.mark.parametrize("silent", [True, False])
@pytest.mark.parametrize(
    "reply",
    [
        _get_response("<html>Log in to this Wi-Fi</html>"),
        _get_response("<html>Bad gateway</html>", status_code=502),
        _get_response('{"message": "API rate limit exceeded"}', status_code=403),
        _get_response(""),
        _get_response("[]"),
        _get_response("{}"),
        _get_response("null"),
        _get_response("[{}]"),
        _get_response(_get_release(None)),
        _get_response(_get_release("not a version")),
        requests.exceptions.ConnectTimeout(),
        requests.exceptions.ConnectionError(),
        requests.exceptions.TooManyRedirects(),
        requests.exceptions.ChunkedEncodingError(),
    ],
    ids=lambda reply: getattr(reply, "text", "") or repr(reply),
)
def test_failed_check(
    presenter: UpdatePresenter,
    dialogs: Dialogs,
    monkeypatch: pytest.MonkeyPatch,
    reply: requests.Response | Exception,
    *,
    silent: bool,
) -> None:
    """No reply may raise, as that would quit the app. The startup check is silent
    and must not disturb the user either."""

    monkeypatch.setattr(requests, "get", Mock(side_effect=[reply]))

    presenter.check_for_updates(silent=silent)

    assert dialogs.call_counts == ((0, 0, 0) if silent else (1, 0, 0))
    assert not presenter._busy_dialog.isVisible()


@pytest.mark.parametrize(
    ("name", "call_counts"), [("v999.0.0", (0, 0, 1)), ("v0.0.1", (0, 1, 0))]
)
def test_successful_check(
    presenter: UpdatePresenter,
    dialogs: Dialogs,
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    call_counts: tuple[int, int, int],
) -> None:
    """The user is told whether a newer version exists."""

    response = _get_response(_get_release(name))
    monkeypatch.setattr(requests, "get", Mock(return_value=response))

    presenter.check_for_updates(silent=False)

    assert dialogs.call_counts == call_counts
