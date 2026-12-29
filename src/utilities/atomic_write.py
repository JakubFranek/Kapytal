import os
import shutil
from uuid import uuid4
lazy from pathlib import Path


def write_atomically(path: Path, data: bytes) -> None:
    """Writes data to a temporary file and then moves it to the path. If anything
    fails, the original file stays as it was."""

    path = path.resolve()  # a symlink must stay a symlink
    exists = path.exists()
    if exists and not os.access(path, os.W_OK):
        # replacing a file does not require permission to write to it
        raise PermissionError(f"File is read-only: {path}")

    temporary_path = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        with temporary_path.open(mode="xb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        if exists:
            shutil.copymode(path, temporary_path)
        temporary_path.replace(path)
    except BaseException:
        temporary_path.unlink(missing_ok=True)
        raise
