import hashlib
import html
import logging
import shutil
import traceback
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Protocol, Self, TypeVar
lazy from collections.abc import Collection
lazy from types import TracebackType

from src.models.user_settings import user_settings
from src.utilities import constants
from src.utilities.atomic_write import write_atomically

BACKUP_SUFFIXES = (".json", ".json.enc")
MIN_BACKUPS_PER_FILE = 3  # kept even if they exceed the size limit


def backup_json_file(file_path: Path) -> dict[Path, OSError]:
    """Backs up the file to all backup directories. Returns the directories
    where it failed and the reasons."""

    dt_now = datetime.now(user_settings.settings.time_zone)

    file_suffix = _get_backup_suffix(file_path)
    file_name_stem = file_path.name.removesuffix(file_suffix)

    # Tells apart files with the same name in different folders
    path_hash = hashlib.sha256(str(file_path.resolve()).encode()).hexdigest()[:6]
    timestamp = dt_now.strftime(constants.TIMESTAMP_FORMAT)
    backup_name = f"{file_name_stem}_{path_hash}_{timestamp}{file_suffix}"

    errors: dict[Path, OSError] = {}
    for backup_directory in user_settings.settings.backup_paths:
        try:
            _backup_json_file_to_directory(file_path, backup_directory, backup_name)
        except OSError as error:
            logging.exception(f"Backup of {file_path} to {backup_directory} failed")
            errors[backup_directory] = error
    return errors


def _backup_json_file_to_directory(
    file_path: Path, backup_directory: Path, backup_name: str
) -> None:
    backup_directory.mkdir(exist_ok=True, parents=True)

    backup_directory_readme = backup_directory / "README.md"
    if not backup_directory_readme.exists():
        readme_path = constants.app_root_path / "saved_data/backups/README.md"
        if readme_path.exists():
            shutil.copyfile(readme_path, backup_directory_readme)
        else:
            logging.warning(
                f"README.md not found in neither {constants.app_root_path} "
                f"nor {backup_directory}"
            )

    backup_path = backup_directory / backup_name
    write_atomically(backup_path, file_path.read_bytes())
    logging.info(f"Backed up {file_path} to {backup_path}")

    _remove_old_backups(backup_directory)


def _remove_old_backups(backup_directory: Path) -> None:
    """Deletes the oldest backups of all files until the size limit is satisfied, but
    always keeps the newest few of each file."""

    size_limit = user_settings.settings.backups_max_size_bytes

    backup_paths = [
        path
        for path in backup_directory.iterdir()
        if path.is_file()
        and path.name.endswith(BACKUP_SUFFIXES)
        and contains_timestamp(path, _get_backup_suffix(path))
    ]
    backup_paths.sort(key=get_datetime_from_file_path)
    total_size = sum(path.stat().st_size for path in backup_paths)

    backups_by_file: defaultdict[tuple[str, str], list[Path]] = defaultdict(list)
    for path in backup_paths:
        suffix = _get_backup_suffix(path)
        name = path.name.removesuffix(suffix)[: -len(constants.TIMESTAMP_EXAMPLE)]
        backups_by_file[name, suffix].append(path)
    kept_paths = {
        path
        for paths in backups_by_file.values()
        for path in paths[-MIN_BACKUPS_PER_FILE:]
    }

    for path in backup_paths:
        if total_size <= size_limit:
            break
        if path in kept_paths:
            continue
        logging.info(f"Removing oldest backup: {path}")
        total_size -= path.stat().st_size
        path.unlink()

    if total_size <= size_limit:
        logging.debug(
            f"Backup size limit satisfied ({total_size} / "
            f"{size_limit} bytes): {backup_directory}"
        )
    else:
        logging.warning(
            f"Only the newest {MIN_BACKUPS_PER_FILE} backups of each file are left, "
            f"size limit of {size_limit} bytes could not be reached: {backup_directory}"
        )


def _get_backup_suffix(path: Path) -> str:
    for suffix in BACKUP_SUFFIXES:
        if path.name.endswith(suffix):
            return suffix
    raise ValueError(f"File {path} does not end with .json or .json.enc")


def contains_timestamp(path: Path, suffix: str) -> bool:
    """Return True if the Path contains a '%Y_%m_%d_%Hh%Mm%Ss' timestamp
    at the end of its stem."""

    stem = str(path).removesuffix(suffix)
    timestamp = stem[-len(constants.TIMESTAMP_EXAMPLE) :]
    try:
        datetime.strptime(timestamp, constants.TIMESTAMP_FORMAT).replace(
            tzinfo=user_settings.settings.time_zone
        )
    except ValueError:
        return False
    else:
        return True


def get_datetime_from_file_path(path: Path) -> datetime:
    """Return datetime from a Path containing a '%Y_%m_%d_%Hh%Mm%Ss' timestamp
    at the end of the stem."""

    if path.name.endswith(".json.enc"):
        suffix = ".json.enc"
    elif path.name.endswith(".json"):
        suffix = ".json"
    elif path.name.endswith(".log"):
        suffix = ".log"
    else:
        raise ValueError(f"File {path} does not end with .json, .json.enc or .log")

    stem = str(path).removesuffix(suffix)
    timestamp = stem[-len(constants.TIMESTAMP_EXAMPLE) :]
    return datetime.strptime(timestamp, constants.TIMESTAMP_FORMAT).replace(
        tzinfo=user_settings.settings.time_zone
    )


def get_exception_display_info(exception: Exception) -> tuple[str, str]:
    exc_traceback = exception.__traceback__
    exc_type = type(exception)
    exc_value = exception

    if exc_traceback is None:
        raise ValueError("Exception traceback is None.")

    filename, line, exc_details = get_exception_info(exc_type, exc_value, exc_traceback)

    error = html.escape(f"{exc_type.__name__}: {exc_value}")
    display_text = f"""<html>The following error has occured:<br/>
        <b>{error}</b><br/><br/>
        It occurred at <b>line {line}</b> of file <b>{filename}</b>.<br/></html>"""

    return display_text, exc_details


def get_exception_info(
    exc_type: type[BaseException],
    exc_value: BaseException,
    exc_traceback: TracebackType | None,
) -> tuple[
    str,
    str,
    str,
]:
    stack_summary = traceback.extract_tb(exc_traceback)
    if stack_summary:
        file_name = Path(stack_summary[-1].filename).name
        line = str(stack_summary[-1].lineno)
    else:  # raised by PyQt, e.g. if an overridden method returns a wrong type
        file_name = line = "unknown"
    exc_details_list = traceback.format_exception(exc_type, exc_value, exc_traceback)
    exc_details = "".join(exc_details_list)

    return file_name, line, exc_details


class TreeItem(Protocol):
    @property
    def children(self) -> Collection[Self]: ...

    @property
    def parent(self) -> Self | None: ...


TreeItemType = TypeVar("TreeItemType", bound=TreeItem)


def flatten_tree[TreeItemType: TreeItem](
    root_items: Collection[TreeItemType],
) -> list[TreeItemType]:
    """Flattens any tree, as long as the root items have a children property."""
    flat_stats: list[TreeItemType] = []
    for stats in root_items:
        flat_stats.append(stats)
        if len(stats.children) > 0:
            flat_stats = flat_stats + flatten_tree(stats.children)
    return flat_stats
