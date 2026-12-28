import json
import time
from typing import Any
lazy from collections.abc import Callable
lazy from pathlib import Path

import pytest
from src.models.json.custom_json_decoder import CustomJSONDecoder
from src.models.record_keeper import RecordKeeper
from src.presenters.file_presenter import (
    EncryptionSession,
    FilePresenter,
    SaveFileWorker,
)
from src.presenters.utilities.event import Event
from src.views.main_view import MainView
lazy from pytestqt.qtbot import QtBot

PASSWORD = "correct password"  # noqa: S105


def _get_record_keeper(payee: str) -> RecordKeeper:
    record_keeper = RecordKeeper()
    record_keeper.add_payee(payee)
    return record_keeper


def _write_file(path: Path, payee: str, password: str | None = None) -> bytes:
    """Creates a file with a single payee and returns its content."""
    worker = SaveFileWorker()
    worker.path = path
    worker.record_keeper = _get_record_keeper(payee)
    worker.encryption_session = EncryptionSession()
    if password is not None:
        worker.encryption_session.password = password
    worker.run()
    return path.read_bytes()


def _read_payees(path: Path, password: str | None = None) -> list[str]:
    if password is None:
        data: dict[str, Any] = json.loads(
            path.read_text(encoding="UTF-8"), cls=CustomJSONDecoder
        )
    else:
        session = EncryptionSession()
        session.password = password
        data = session.decrypt(path.read_bytes())
    return data["data"]["payees"]


class App:
    """FilePresenter with a real MainView. Only the dialogs are replaced."""

    def __init__(self, qtbot: QtBot, monkeypatch: pytest.MonkeyPatch) -> None:
        self._qtbot = qtbot
        self._monkeypatch = monkeypatch
        monkeypatch.setattr(FilePresenter, "event_load_record_keeper", Event())
        self.view = MainView()
        qtbot.add_widget(self.view)
        self.record_keeper = RecordKeeper()
        self.presenter = FilePresenter(self.view, self.record_keeper)
        self.presenter.event_load_record_keeper.append(self._load_record_keeper)

    def _load_record_keeper(self, record_keeper: RecordKeeper) -> None:
        self.record_keeper = record_keeper
        self.presenter.load_record_keeper(record_keeper)

    @property
    def payees(self) -> list[str]:
        return [payee.name for payee in self.record_keeper.payees]

    def wait(self) -> None:
        """Waits until the running file operation ends."""
        self._qtbot.waitUntil(lambda: not self.presenter._busy_indicator.isVisible())

    def load(self, path: Path) -> None:
        self.presenter.load_from_file(path)
        self.wait()

    def save(self, *, callback: Callable[[], None] | None = None) -> None:
        self.presenter.save_to_file(
            self.record_keeper, save_as=False, callback=callback
        )
        self.wait()

    def save_as(self, path: Path) -> bool:
        self._monkeypatch.setattr(self.view, "get_save_path", lambda: str(path))
        started = self.presenter.save_to_file(self.record_keeper, save_as=True)
        if started:
            self.wait()
        return started


@pytest.fixture
def app(qtbot: QtBot, monkeypatch: pytest.MonkeyPatch) -> App:
    return App(qtbot, monkeypatch)


def test_worker_thread_is_not_deleted_while_running(
    app: App, qtbot: QtBot, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Qt aborts the whole process if a running QThread is deleted."""

    run = SaveFileWorker.run

    def run_slowly(self: SaveFileWorker) -> None:
        run(self)
        time.sleep(0.2)  # the finished signal was already emitted

    monkeypatch.setattr(SaveFileWorker, "run", run_slowly)

    assert app.save_as(tmp_path / "file.json")
    qtbot.wait(300)
    app.save()

    assert _read_payees(tmp_path / "file.json") == []
