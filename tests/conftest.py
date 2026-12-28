lazy from pathlib import Path

import pytest
from hypothesis import settings
from src.utilities import constants

settings.register_profile("dev", max_examples=10)
settings.register_profile("default", max_examples=100)
settings.register_profile("thorough", max_examples=1000)


@pytest.fixture(autouse=True)
def _temporary_user_folders(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Keeps tests away from the real settings, recent files, backups and logs."""

    folder = tmp_path_factory.mktemp("user")
    set_app_root_path = constants.set_app_root_path

    def redirect() -> None:
        for name, path in (
            ("settings_path", folder / constants.SETTINGS_FILE_NAME),
            ("recent_files_path", folder / constants.RECENT_FILES_FILE_NAME),
            ("backups_directory", folder / constants.BACKUPS_FOLDER_NAME),
            ("logs_directory", folder / constants.LOGS_FOLDER_NAME),
        ):
            monkeypatch.setattr(constants, name, path, raising=False)

    def set_app_root_path_and_redirect(path: Path) -> None:
        set_app_root_path(path)
        redirect()

    monkeypatch.setattr(constants, "set_app_root_path", set_app_root_path_and_redirect)
    redirect()
