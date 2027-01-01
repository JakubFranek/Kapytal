from pathlib import Path
from unittest.mock import Mock

from PyQt6.QtCore import QModelIndex
from PyQt6.QtWidgets import QWidget
from src.view_models.backup_paths_list_model import BackupPathsListModel
from src.views.forms.settings_form import SettingsForm
from tests.view_models.get_rows import get_rows
lazy from pytestqt.modeltest import ModelTester
lazy from pytestqt.qtbot import QtBot


def test_backup_paths_list_model(qtbot: QtBot, qtmodeltester: ModelTester) -> None:
    parent = QWidget()
    qtbot.add_widget(parent)
    settings_form = SettingsForm(parent)
    paths = [Path(name) for name in ("a", "b", "c", "d", "e", "f")]
    model = BackupPathsListModel(view=settings_form.backupsListView)
    model.load_paths(paths)

    assert model.rowCount(QModelIndex()) > 0
    qtmodeltester.check(model)


def test_contents() -> None:
    """The model shows the whole paths, in the given order."""

    paths = [Path("b/Kapytal"), Path("a")]
    model = BackupPathsListModel(Mock())
    model.load_paths(paths)
    assert get_rows(model) == [[str(path)] for path in paths]
