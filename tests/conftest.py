import locale
lazy from pathlib import Path

import pytest
from hypothesis import settings
from src.utilities import constants
lazy from PyQt6.QtCore import QLocale
lazy from PyQt6.QtWidgets import QWidget
lazy from pytestqt.qtbot import QtBot

# Hypothesis tries 100 examples per test. Use "pytest --hypothesis-profile=dev" for a
# quick run, or "thorough" to look for rare failures.
settings.register_profile("dev", max_examples=10)
settings.register_profile("thorough", max_examples=1000)


@pytest.fixture(autouse=True)
def _locale(request: pytest.FixtureRequest) -> None:
    """Formatted numbers do not depend on the system or on previous tests. Tests which
    need Qt use a locale with a separator of thousands, because Python must be able to
    read the numbers written by Qt."""

    name = "C"
    if "qapp" in request.fixturenames:
        request.getfixturevalue("qapp")  # QApplication sets the locale of the system
        QLocale.setDefault(QLocale("en_US"))
        name = "en_US.UTF-8"
    locale.setlocale(locale.LC_ALL, name)


@pytest.fixture
def parent_widget(qtbot: QtBot) -> QWidget:
    """Parent of a tested widget. It has to live as long as the test, because Qt deletes
    the children of a deleted widget."""

    parent = QWidget()
    qtbot.add_widget(parent)
    return parent


@pytest.fixture(autouse=True)
def _temporary_user_folders(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Keeps tests away from the real settings, recent files, backups, logs
    and demo files."""

    folder = tmp_path_factory.mktemp("user")
    set_app_root_path = constants.set_app_root_path

    def redirect() -> None:
        for name, path in (
            ("settings_path", folder / constants.SETTINGS_FILE_NAME),
            ("recent_files_path", folder / constants.RECENT_FILES_FILE_NAME),
            ("backups_directory", folder / constants.BACKUPS_FOLDER_NAME),
            ("logs_directory", folder / constants.LOGS_FOLDER_NAME),
            ("demo_basic_file_path", folder / constants.DEMO_BASIC_FILE_NAME),
            ("demo_mortgage_file_path", folder / constants.DEMO_MORTGAGE_FILE_NAME),
            (
                "template_category_en_file_path",
                folder / constants.TEMPLATE_CATEGORY_EN_FILE_NAME,
            ),
            (
                "template_category_cz_file_path",
                folder / constants.TEMPLATE_CATEGORY_CZ_FILE_NAME,
            ),
        ):
            monkeypatch.setattr(constants, name, path, raising=False)

    def set_app_root_path_and_redirect(path: Path) -> None:
        set_app_root_path(path)
        redirect()

    monkeypatch.setattr(constants, "set_app_root_path", set_app_root_path_and_redirect)
    redirect()
