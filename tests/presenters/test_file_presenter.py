import json
import logging
import threading
import time
from typing import Any
lazy from collections.abc import Callable
lazy from pathlib import Path

import pytest
from src.models.json.custom_json_decoder import CustomJSONDecoder
from src.models.record_keeper import RecordKeeper
from src.models.user_settings import user_settings
from src.presenters import file_presenter
from src.presenters.file_presenter import (
    EncryptionSession,
    FilePresenter,
    SaveFileWorker,
)
from src.utilities import constants
from src.views.dialogs.password_dialog import PasswordDialog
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
        self.view = MainView()
        qtbot.add_widget(self.view)
        self.record_keeper = RecordKeeper()
        self.presenter = FilePresenter(self.view, self.record_keeper)
        self.presenter.event_load_record_keeper.append(self._load_record_keeper)

        self.errors: list[str | Exception] = []
        self.passwords: list[str | None] = []
        self.save_answers: list[bool | None] = []
        monkeypatch.setattr(PasswordDialog, "exec", self._get_password_stub())
        monkeypatch.setattr(self.view, "ask_save_before_close", self._answer_save)
        for name in ("display_error_message", "handle_exception"):
            monkeypatch.setattr(
                file_presenter, name, lambda error, **_: self.errors.append(error)
            )

    def _get_password_stub(self) -> Callable[[PasswordDialog], int]:
        """Enters the next password, or clicks Cancel if it is None."""

        def enter_password(dialog: PasswordDialog) -> int:
            password = self.passwords.pop(0)
            if password is None:
                dialog.signal_cancel.emit()
            else:
                dialog.passwordLineEdit.setText(password)
                dialog.signal_ok.emit()
            return dialog.result()

        return enter_password

    def _answer_save(self) -> bool | None:
        return self.save_answers.pop(0)

    def _load_record_keeper(self, record_keeper: RecordKeeper) -> None:
        self.record_keeper = record_keeper
        self.presenter.load_record_keeper(record_keeper)

    def edit(self, payee: str) -> None:
        self.record_keeper.add_payee(payee)
        self.presenter.update_unsaved_changes(unsaved_changes=True)

    @property
    def payees(self) -> list[str]:
        return [payee.name for payee in self.record_keeper.payees]

    def wait(self) -> None:
        """Waits until the running file operation ends."""
        self._qtbot.waitUntil(lambda: not self.presenter._busy_indicator.isVisible())

    def wait_until_loaded(self, payee: str) -> None:
        """Waits for a load which starts only after a save ends."""
        self._qtbot.waitUntil(lambda: self.payees == [payee])
        self.wait()

    def load(
        self, path: Path, *passwords: str | None, as_template: bool = False
    ) -> bool:
        self.passwords = list(passwords)
        started = self.presenter.load_from_file(path, as_template=as_template)
        if started:
            self.wait()
        assert self.passwords == []
        return started

    def save(self, *, callback: Callable[[], None] | None = None) -> None:
        self.presenter.save_to_file(
            self.record_keeper, save_as=False, callback=callback
        )
        self.wait()

    def save_as(self, path: Path, *passwords: str | None) -> bool:
        self.passwords = list(passwords)
        self._monkeypatch.setattr(self.view, "get_save_path", lambda: str(path))
        started = self.presenter.save_to_file(self.record_keeper, save_as=True)
        if started:
            self.wait()
        assert self.passwords == []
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


def test_other_operations_are_refused_while_saving(
    app: App, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Save, Open and New File do nothing until a running save ends."""

    path_a = tmp_path / "a.json"
    path_b = tmp_path / "b.json"
    _write_file(path_b, "B")
    app.edit("A")
    monkeypatch.setattr(app.view, "get_save_path", lambda: str(path_a))
    presenter = app.presenter
    saves = 0
    run = SaveFileWorker.run

    def count_saves(self: SaveFileWorker) -> None:
        nonlocal saves
        saves += 1
        run(self)

    monkeypatch.setattr(SaveFileWorker, "run", count_saves)

    # the worker cannot finish before the next events are processed
    assert presenter.save_to_file(app.record_keeper, save_as=True)
    app.save_answers = [False, False]
    assert not presenter.load_from_file(path_b)
    assert not presenter.save_to_file(app.record_keeper, save_as=True)
    presenter.create_new_file()
    app.wait()

    assert saves == 1
    assert app.payees == ["A"]
    assert _read_payees(path_a) == ["A"]
    assert app.load(path_b)  # possible again
    assert app.payees == ["B"]


def test_views_are_updated_by_the_ui_thread(
    app: App, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Signals of the workers are handled in the UI thread."""

    threads: dict[str, int] = {}

    def record_thread(name: str) -> None:
        function = getattr(FilePresenter, name)

        def wrapper(*args: Any, **kwargs: Any) -> None:
            threads[name] = threading.get_ident()
            function(*args, **kwargs)

        monkeypatch.setattr(FilePresenter, name, wrapper)

    names = (
        "_update_load_progress",
        "_file_load_completed",
        "_update_file_save_progress",
        "_update_file_save_status_text",
        "_update_file_save_progress_bar_range",
        "_file_save_completed",
        "_worker_operation_failed",
    )
    for name in names:
        record_thread(name)

    app.load(constants.demo_basic_file_path)
    app.save_as(tmp_path / "a.json")
    app.save_as(tmp_path / "missing folder" / "a.json")

    assert threads == dict.fromkeys(names, threading.get_ident())


@pytest.fixture(params=[None, "password of A"])
def app_with_a(
    app: App, request: pytest.FixtureRequest, tmp_path: Path
) -> tuple[App, Path, str | None]:
    """File A is open and has unsaved changes. The user will not save them before
    opening another file."""

    password: str | None = request.param
    path = tmp_path / ("a.json" if password is None else "a.json.enc")
    _write_file(path, "A", password)
    app.load(path, *([] if password is None else [password]))
    assert app.payees == ["A"]
    assert app.errors == []
    app.edit("A2")
    app.save_answers = [False]
    return app, path, password


def _assert_a_is_still_open(app: App, path: Path, password: str | None) -> None:
    assert app.payees == ["A", "A2"]
    assert str(path) in app.view.windowTitle()
    assert app.presenter.unsaved_changes
    app.save()
    assert _read_payees(path, password) == ["A", "A2"]


@pytest.mark.parametrize("content", [None, "{", '{"data": {}}'])
def test_failed_load(
    app_with_a: tuple[App, Path, str | None], tmp_path: Path, content: str | None
) -> None:
    """A file that cannot be loaded leaves the open file unchanged."""

    app, path_a, password_a = app_with_a
    path_b = tmp_path / "b.json"
    if content is not None:
        path_b.write_text(content)

    app.load(path_b)

    assert len(app.errors) == 1
    assert app.save_answers == []
    _assert_a_is_still_open(app, path_a, password_a)
    assert (path_b.read_text() if path_b.exists() else None) == content


@pytest.mark.parametrize(
    "passwords",
    [
        [None],
        ["wrong password", None],
        ["wrong password", "wrong again", None],
    ],
)
def test_cancelled_password_of_loaded_file(
    app_with_a: tuple[App, Path, str | None],
    tmp_path: Path,
    passwords: list[str | None],
) -> None:
    """Cancelling the password dialog leaves the open file unchanged."""

    app, path_a, password_a = app_with_a
    path_b = tmp_path / "b.json.enc"
    content = _write_file(path_b, "B", PASSWORD)

    app.load(path_b, *passwords)

    assert len(app.errors) == len(passwords) - 1
    assert app.save_answers == []  # asked only once
    _assert_a_is_still_open(app, path_a, password_a)
    assert path_b.read_bytes() == content


def test_cancelled_password_which_is_the_same(app: App, tmp_path: Path) -> None:
    """The password of the open file is not used if the dialog is cancelled."""

    _write_file(tmp_path / "a.json.enc", "A", PASSWORD)
    _write_file(tmp_path / "b.json.enc", "B", PASSWORD)
    app.load(tmp_path / "a.json.enc", PASSWORD)

    assert not app.load(tmp_path / "b.json.enc", None)

    assert app.payees == ["A"]


def test_correct_password_after_a_wrong_one(
    app_with_a: tuple[App, Path, str | None],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """A second attempt opens the file and later saves go to it."""

    app, path_a, password_a = app_with_a
    path_b = tmp_path / "b.json.enc"
    _write_file(path_b, "B", PASSWORD)
    backups: list[Path] = []
    monkeypatch.setattr(file_presenter, "backup_json_file", backups.append)

    app.load(path_b, "wrong password", PASSWORD)

    assert app.payees == ["B"]
    assert backups == [path_b]  # not repeated for each attempt
    app.edit("B2")
    app.save()
    assert _read_payees(path_b, PASSWORD) == ["B", "B2"]
    assert _read_payees(path_a, password_a) == ["A"]


@pytest.mark.parametrize(
    ("name", "passwords"), [("c.json", []), ("c.json.enc", [PASSWORD])]
)
def test_failed_save_as(
    app_with_a: tuple[App, Path, str | None],
    tmp_path: Path,
    name: str,
    passwords: list[str],
) -> None:
    """A failed Save As leaves the open file and its password unchanged."""

    app, path_a, password_a = app_with_a

    app.save_as(tmp_path / "missing folder" / name, *passwords)

    assert len(app.errors) == 1
    _assert_a_is_still_open(app, path_a, password_a)


def test_cancelled_save_as(
    app_with_a: tuple[App, Path, str | None], tmp_path: Path
) -> None:
    """Save As without a password writes nothing."""

    app, path_a, password_a = app_with_a

    assert not app.save_as(tmp_path / "c.json.enc", None)

    assert not (tmp_path / "c.json.enc").exists()
    _assert_a_is_still_open(app, path_a, password_a)


@pytest.mark.parametrize("new_file", [True, False])
def test_save_as_with_the_same_password(
    app: App, tmp_path: Path, *, new_file: bool
) -> None:
    """Save As can use the password of the previously opened file."""

    _write_file(tmp_path / "a.json.enc", "A", PASSWORD)
    app.load(tmp_path / "a.json.enc", PASSWORD)
    if new_file:
        app.presenter.create_new_file()

    assert app.save_as(tmp_path / "b.json.enc", PASSWORD)

    payees = [] if new_file else ["A"]
    assert _read_payees(tmp_path / "b.json.enc", PASSWORD) == payees


def test_save_as_changes_the_open_file(
    app_with_a: tuple[App, Path, str | None], tmp_path: Path
) -> None:
    """After Save As, later saves go to the new file."""

    app, path_a, password_a = app_with_a
    path_c = tmp_path / "c.json"

    app.save_as(path_c)
    app.edit("C")
    app.save()

    assert _read_payees(path_c) == ["A", "A2", "C"]
    assert _read_payees(path_a, password_a) == ["A"]
    assert str(path_c) in app.view.windowTitle()


def test_cleanup_after_failed_load(app: App, tmp_path: Path) -> None:
    """A failed load enables view updates and logging again."""

    (tmp_path / "b.json").write_text('{"data": {}}')  # fails in RecordKeeper

    app.load(tmp_path / "b.json")

    assert len(app.errors) == 1
    assert app.view.account_tree_widget.treeView.updatesEnabled()
    assert app.view.transaction_table_widget.tableView.updatesEnabled()
    assert logging.root.manager.disable == logging.NOTSET


def test_cleanup_after_failed_save(app: App, tmp_path: Path) -> None:
    """A failed save enables view updates again."""

    app.save_as(tmp_path / "missing folder" / "a.json")

    assert len(app.errors) == 1
    assert app.view.account_tree_widget.treeView.updatesEnabled()
    assert app.view.transaction_table_widget.tableView.updatesEnabled()


@pytest.mark.parametrize("content", ["", '["/a.json", "/b', "null"])
def test_damaged_recent_files_are_ignored(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch, content: str
) -> None:
    """The app starts even if the list of recent files is damaged."""

    constants.recent_files_path.write_text(content)

    app = App(qtbot, monkeypatch)

    assert app.presenter.recent_file_paths == ()


@pytest.fixture
def backup_folders(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> list[Path]:
    """The first and the last folder cannot be used."""

    (tmp_path / "file").write_text("")
    folders = [tmp_path / "file" / "1", tmp_path / "2", tmp_path / "file" / "3"]
    monkeypatch.setattr(user_settings.settings, "_backup_paths", folders)
    return folders


def _assert_backed_up_with_warning(
    app: App, path: Path, backup_folders: list[Path]
) -> None:
    (backup,) = backup_folders[1].glob(f"{path.stem}_*.json")
    assert backup.read_bytes() == path.read_bytes()
    (warning,) = app.errors
    assert [str(folder) in str(warning) for folder in backup_folders] == [
        True,
        False,
        True,
    ]


def test_load_with_failing_backup_folders(
    app: App, tmp_path: Path, backup_folders: list[Path]
) -> None:
    """Unavailable backup folders do not prevent opening a file."""

    _write_file(tmp_path / "a.json", "A")

    assert app.load(tmp_path / "a.json")

    assert app.payees == ["A"]
    _assert_backed_up_with_warning(app, tmp_path / "a.json", backup_folders)


@pytest.mark.parametrize("content", ["{", '{"data": {}}'])
def test_unreadable_file_is_not_backed_up(
    app: App, tmp_path: Path, backup_folders: list[Path], content: str
) -> None:
    """Opening a damaged file again and again must not push out the good backups."""

    path = tmp_path / "a.json"
    path.write_text(content)

    app.load(path)

    assert len(app.errors) == 1
    assert not backup_folders[1].exists()


def test_save_with_failing_backup_folders(
    app: App, tmp_path: Path, backup_folders: list[Path]
) -> None:
    """The operation waiting for a save continues even if the backup fails."""

    app.save_as(tmp_path / "a.json")
    app.errors.clear()
    for backup in backup_folders[1].glob("a_*.json"):
        backup.unlink()
    app.edit("A")
    warnings_before_callback: list[int] = []

    app.save(callback=lambda: warnings_before_callback.append(len(app.errors)))

    assert warnings_before_callback == [1]
    assert not app.presenter.unsaved_changes
    assert _read_payees(tmp_path / "a.json") == ["A"]
    _assert_backed_up_with_warning(app, tmp_path / "a.json", backup_folders)


def _assert_template_is_open(app: App, template: Path, content: bytes) -> None:
    assert app.payees == ["Template"]
    assert template.name not in app.view.windowTitle()
    assert not app.view.actionSave.isEnabled()
    assert template not in app.presenter.recent_file_paths

    app.edit("Mine")
    path = template.with_name("mine.json")
    app.save_as(path)
    app.edit("Mine 2")
    app.save()

    assert _read_payees(path) == ["Mine", "Mine 2", "Template"]
    assert template.read_bytes() == content


def test_template_is_never_overwritten(app: App, tmp_path: Path) -> None:
    """Data created from a template are saved to a file chosen by the user."""

    template = tmp_path / "template.json"
    content = _write_file(template, "Template")

    app.load(template, as_template=True)

    _assert_template_is_open(app, template, content)


def test_template_opened_after_saving_changes(app: App, tmp_path: Path) -> None:
    """The file is still opened as a template if the open file must be saved first."""

    template = tmp_path / "template.json"
    content = _write_file(template, "Template")
    _write_file(tmp_path / "a.json", "A")
    app.load(tmp_path / "a.json")
    app.edit("A2")
    app.save_answers = [True]

    app.load(template, as_template=True)
    app.wait_until_loaded("Template")

    assert _read_payees(tmp_path / "a.json") == ["A", "A2"]
    _assert_template_is_open(app, template, content)


def test_save_as_updates_recent_files(app: App, tmp_path: Path) -> None:
    """The last saved file is offered as the most recent file after a restart."""

    _write_file(tmp_path / "a.json", "A")
    app.load(tmp_path / "a.json")

    app.save_as(tmp_path / "b.json")

    paths = (tmp_path / "b.json", tmp_path / "a.json")
    assert app.presenter.recent_file_paths == paths
    saved_paths = json.loads(constants.recent_files_path.read_text(encoding="UTF-8"))
    assert saved_paths == [str(path) for path in paths]


def test_number_of_recent_files_is_limited(app: App, tmp_path: Path) -> None:
    """Only the 10 most recent files are kept."""

    paths = [tmp_path / f"{i}.json" for i in range(12)]

    for path in paths:
        app.presenter._add_recent_path(path)

    assert app.presenter.recent_file_paths == tuple(reversed(paths[2:]))


def test_missing_file_is_removed_from_recent_files(app: App, tmp_path: Path) -> None:
    """A deleted file is not offered again after a failed attempt to open it."""

    for name in ("a.json", "b.json"):
        app.save_as(tmp_path / name)
    (tmp_path / "b.json").unlink()

    assert not app.load(tmp_path / "b.json")

    assert len(app.errors) == 1
    assert app.presenter.recent_file_paths == (tmp_path / "a.json",)


def test_recent_files_which_cannot_be_saved(app: App, tmp_path: Path) -> None:
    """The list of recent files is not important enough to interrupt a save."""

    constants.recent_files_path = tmp_path / "missing folder" / "recent_files.json"
    callbacks: list[str] = []
    app.save_as(tmp_path / "a.json")
    app.edit("A")

    app.save(callback=lambda: callbacks.append("called"))

    assert callbacks == ["called"]
    assert _read_payees(tmp_path / "a.json") == ["A"]


def test_log_of_loaded_file(
    app: App, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """The log contains the number of payees, not of tags."""

    path = tmp_path / "file.json"
    _write_file(path, "Payee")
    caplog.set_level("INFO")

    app.load(path)

    assert "Tags: 0, Payees: 1" in caplog.text
