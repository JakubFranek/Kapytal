"""Old backups and logs are deleted when their folder is larger than the limit."""

import re
from datetime import datetime
from typing import Self
lazy from collections.abc import Callable
lazy from datetime import tzinfo
lazy from pathlib import Path

import pytest
from src.models.user_settings import user_settings
from src.utilities import constants, general
from src.utilities.general import backup_json_file
from src.utilities.logging_utils import remove_old_logs

SIZE = 100


@pytest.fixture
def folder(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """The only backup folder. There is space for five backups or logs."""

    constants.set_app_root_path(tmp_path)
    folder = tmp_path / "backups"
    folder.mkdir()
    (folder / "README.md").touch()
    settings = user_settings.settings
    monkeypatch.setattr(settings, "_backup_paths", [folder])
    monkeypatch.setattr(settings, "_backups_max_size_bytes", 5 * SIZE)
    monkeypatch.setattr(settings, "_logs_max_size_bytes", 5 * SIZE)
    return folder


@pytest.fixture
def back_up(
    folder: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Callable[[str, int], None]:
    """Backs up a file on a day of January 2024."""

    del folder

    def back_up(name: str, day: int) -> None:
        class FixedDatetime(datetime):
            @classmethod
            def now(cls, tz: tzinfo | None = None) -> Self:
                return cls(2024, 1, day, tzinfo=tz)

        monkeypatch.setattr(general, "datetime", FixedDatetime)
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(b" " * SIZE)
        assert backup_json_file(path) == {}

    return back_up


def _get_days(folder: Path, name: str, suffix: str) -> list[int]:
    """Returns the days of all backups of one file."""

    pattern = (
        rf"{re.escape(name)}(_[0-9a-f]{{6}})?_2024_01_(\d\d)_\w+{re.escape(suffix)}"
    )
    matches = [re.fullmatch(pattern, path.name) for path in folder.iterdir()]
    return sorted(int(match[2]) for match in matches if match)


def test_frequent_saves_keep_backups_of_other_files(
    folder: Path, back_up: Callable[[str, int], None]
) -> None:
    """The newest three backups of each file are kept. The other ones are deleted from
    the oldest until the limit is satisfied, regardless of their file type."""

    back_up("rare.json", 1)
    back_up("old.json.enc", 2)
    for day in range(3, 7):
        back_up("old.json.enc", day)
    for day in range(10, 20):
        back_up("daily.json", day)

    assert _get_days(folder, "rare", ".json") == [1]
    assert _get_days(folder, "old", ".json.enc") == [4, 5, 6]
    assert _get_days(folder, "daily", ".json") == [17, 18, 19]


def test_backups_below_limit_are_kept(
    folder: Path, back_up: Callable[[str, int], None]
) -> None:
    """A file can have more than three backups if there is space for them."""

    for day in range(1, 9):
        back_up("file.json", day)
    assert _get_days(folder, "file", ".json") == [4, 5, 6, 7, 8]


def test_names_with_dots(folder: Path, back_up: Callable[[str, int], None]) -> None:
    """Backups of such files are counted and deleted like all others."""

    for day in range(1, 9):
        back_up("my.budget.json", day)
    assert _get_days(folder, "my.budget", ".json") == [4, 5, 6, 7, 8]


def test_files_with_the_same_name(
    folder: Path, back_up: Callable[[str, int], None]
) -> None:
    """Files with the same name in different folders are different files. Frequent saves
    of one keep the newest three backups of the other one."""

    for day in range(1, 5):
        back_up("private/finance.json", day)
    for day in range(11, 19):
        back_up("work/finance.json", day)

    assert _get_days(folder, "finance", ".json") == [2, 3, 4, 16, 17, 18]


def test_backups_with_old_names(
    folder: Path, back_up: Callable[[str, int], None]
) -> None:
    """Backups made before names contained a code for the folder are counted, and the
    newest three of them are kept like those of another file."""

    for day in range(1, 5):
        path = folder / f"file_2024_01_0{day}_10h00m00s.json"
        path.write_bytes(b" " * SIZE)
    for day in range(11, 19):
        back_up("file.json", day)

    assert _get_days(folder, "file", ".json") == [2, 3, 4, 16, 17, 18]


def test_other_files_are_never_deleted(
    folder: Path, back_up: Callable[[str, int], None]
) -> None:
    """Only files which look like backups are deleted."""

    others = [folder / "data.json", folder / "notes_2024_01_01_00h00m00s.txt"]
    for path in others:
        path.write_bytes(b" " * 10 * SIZE)
    for day in range(1, 9):
        back_up("file.json", day)
    assert all(path.exists() for path in others)
    assert _get_days(folder, "file", ".json") == [4, 5, 6, 7, 8]


@pytest.mark.usefixtures("folder")
def test_old_logs() -> None:
    """The oldest logs are deleted."""

    constants.logs_directory.mkdir(parents=True)
    for day in range(1, 9):
        path = constants.logs_directory / f"debug_2024_01_0{day}_10h00m00s.log"
        path.write_bytes(b" " * SIZE)
    remove_old_logs()
    days = sorted(int(path.name[14:16]) for path in constants.logs_directory.iterdir())
    assert days == [4, 5, 6, 7, 8]
