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
