from pathlib import Path
lazy from collections.abc import Callable

import pytest
from PyQt6.QtWidgets import QFileDialog, QMessageBox
from src.utilities import constants
from src.views import icons
from src.views.main_view import MainView
lazy from pytestqt.qtbot import QtBot

ENCRYPTED = "Encrypted JSON file (*.json.enc)"
UNENCRYPTED = "JSON file (*.json)"


@pytest.fixture
def view(qtbot: QtBot) -> MainView:
    constants.set_app_root_path(Path(__file__).resolve().parents[2])
    icons.setup()
    view = MainView()
    qtbot.add_widget(view)
    return view


class Dialogs:
    """Answers the file dialog and the question about overwriting."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.selections: list[tuple[str, str]] = []
        self.answers: list[QMessageBox.StandardButton] = []
        self.questions: list[str] = []
        monkeypatch.setattr(
            QFileDialog, "getSaveFileName", lambda *_, **__: self.selections.pop(0)
        )
        monkeypatch.setattr(QMessageBox, "exec", self._get_question_stub())

    def _get_question_stub(
        self,
    ) -> Callable[[QMessageBox], QMessageBox.StandardButton]:
        def answer(message_box: QMessageBox) -> QMessageBox.StandardButton:
            self.questions.append(message_box.text())
            return self.answers.pop(0)

        return answer


@pytest.fixture
def dialogs(monkeypatch: pytest.MonkeyPatch) -> Dialogs:
    return Dialogs(monkeypatch)


@pytest.mark.parametrize(
    ("typed_name", "filter_", "name"),
    [
        ("finance", ENCRYPTED, "finance.json.enc"),
        ("finance", UNENCRYPTED, "finance.json"),
        ("finance.json", ENCRYPTED, "finance.json.enc"),
        ("finance.json.enc", UNENCRYPTED, "finance.json"),
    ],
)
def test_save_path_of_another_existing_file(
    view: MainView,
    dialogs: Dialogs,
    tmp_path: Path,
    typed_name: str,
    filter_: str,
    name: str,
) -> None:
    """If the added extension leads to an existing file, the user must agree
    with overwriting it, or can choose another file."""

    (tmp_path / name).write_text("")
    selection = (str(tmp_path / typed_name), filter_)

    dialogs.selections = [selection]
    dialogs.answers = [QMessageBox.StandardButton.Yes]
    assert view.get_save_path() == str(tmp_path / name)
    assert str(tmp_path / name) in dialogs.questions[0]

    dialogs.selections = [selection, (str(tmp_path / "other"), filter_)]
    dialogs.answers = [QMessageBox.StandardButton.No]
    assert Path(view.get_save_path()).name.startswith("other.json")

    dialogs.selections = [selection, ("", "")]
    dialogs.answers = [QMessageBox.StandardButton.No]
    assert view.get_save_path() == ""


def test_save_path_without_a_question(
    view: MainView, dialogs: Dialogs, tmp_path: Path
) -> None:
    """New files need no question, and the file dialog itself already asked
    about files selected with their full name."""

    (tmp_path / "old.json").write_text("")
    dialogs.selections = [
        (str(tmp_path / "new"), UNENCRYPTED),
        (str(tmp_path / "old.json"), UNENCRYPTED),
    ]

    assert view.get_save_path() == str(tmp_path / "new.json")
    assert view.get_save_path() == str(tmp_path / "old.json")

    assert dialogs.questions == []
