import os
lazy from collections.abc import Callable, Generator
lazy from pathlib import Path

import pytest
from src.models.json.custom_json_encoder import CustomJSONEncoder
from src.models.record_keeper import RecordKeeper
from src.models.user_settings import user_settings
from src.presenters.file_presenter import (
    EncryptionSession,
    FilePresenter,
    SaveFileWorker,
)
from src.utilities import constants
from src.utilities.atomic_write import write_atomically
from src.utilities.general import backup_json_file

resource = pytest.importorskip("resource")  # not available on Windows


@pytest.fixture
def _full_disk() -> Generator[None]:
    """Writing fails after 10 bytes, similar to a full disk."""
    limits = resource.getrlimit(resource.RLIMIT_FSIZE)
    resource.setrlimit(resource.RLIMIT_FSIZE, (10, limits[1]))
    yield
    resource.setrlimit(resource.RLIMIT_FSIZE, limits)


def _save_data(path: Path, password: str | None = None) -> None:
    worker = SaveFileWorker()
    worker.path = path
    worker.record_keeper = RecordKeeper()
    worker.encryption_session = EncryptionSession()
    if password is not None:
        worker.encryption_session.password = password
    worker.run()
    raise worker.exception


def _save_encrypted_data(path: Path) -> None:
    _save_data(path, "password")


def _save_settings(path: Path) -> None:
    constants.settings_path = path
    user_settings.save()


def _save_recent_files(path: Path) -> None:
    constants.recent_files_path = path
    presenter = FilePresenter.__new__(FilePresenter)  # the view is not needed
    presenter._recent_paths = [path]
    presenter._save_recent_paths()


@pytest.mark.usefixtures("_full_disk")
@pytest.mark.parametrize(
    "save", [_save_data, _save_encrypted_data, _save_settings, _save_recent_files]
)
def test_failed_save_keeps_the_original_file(
    save: Callable[[Path], None], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A write interrupted by a full disk does not damage the file."""

    monkeypatch.setattr(user_settings, "_json_encoder", CustomJSONEncoder)
    path = tmp_path / "file.json"
    path.write_text("original")

    with pytest.raises(OSError, match="File too large"):
        save(path)

    assert path.read_text() == "original"
    assert list(tmp_path.iterdir()) == [path]  # no temporary file is left behind


@pytest.mark.usefixtures("_full_disk")
def test_failed_backup_leaves_no_incomplete_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A backup interrupted by a full disk must not look like a good backup."""

    constants.set_app_root_path(tmp_path)
    folder = tmp_path / "backups"
    monkeypatch.setattr(user_settings.settings, "_backup_paths", [folder])
    path = tmp_path / "file.json"
    path.symlink_to(__file__)  # any file with more than 10 bytes

    errors = backup_json_file(path)

    assert list(errors) == [folder]
    assert list(folder.iterdir()) == []


def test_write(tmp_path: Path) -> None:
    """Both a new and an existing file get the new content."""

    path = tmp_path / "file.json"
    write_atomically(path, b"first")
    assert path.read_bytes() == b"first"
    write_atomically(path, b"second")
    assert path.read_bytes() == b"second"
    assert list(tmp_path.iterdir()) == [path]


def test_write_keeps_symlink(tmp_path: Path) -> None:
    """The target of a symlink is written, the link itself stays."""

    target = tmp_path / "folder" / "target.json"
    target.parent.mkdir()
    target.write_text("original")
    link = tmp_path / "link.json"
    link.symlink_to(target)

    write_atomically(link, b"new")

    assert link.is_symlink()
    assert target.read_bytes() == b"new"


def test_write_keeps_permissions(tmp_path: Path) -> None:
    """An existing file keeps its permissions."""

    path = tmp_path / "file.json"
    path.write_text("original")
    path.chmod(0o640)

    write_atomically(path, b"new")

    assert path.stat().st_mode & 0o777 == 0o640


def test_new_file_has_default_permissions(tmp_path: Path) -> None:
    """A new file has the same permissions as any other new file."""

    (tmp_path / "normal.json").write_text("")

    write_atomically(tmp_path / "file.json", b"")

    expected_mode = (tmp_path / "normal.json").stat().st_mode
    assert (tmp_path / "file.json").stat().st_mode == expected_mode


@pytest.mark.skipif(os.geteuid() == 0, reason="root can write to read-only files")
def test_write_to_read_only_file(tmp_path: Path) -> None:
    """A read-only file is not replaced."""

    path = tmp_path / "file.json"
    path.write_text("original")
    path.chmod(0o444)

    with pytest.raises(PermissionError):
        write_atomically(path, b"new")

    assert path.read_text() == "original"
