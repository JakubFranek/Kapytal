import json
import logging
from datetime import datetime
lazy from pathlib import Path

from src.models.user_settings.user_settings_class import UserSettings
from src.utilities import constants
from src.utilities.atomic_write import write_atomically

settings: UserSettings = UserSettings()  # this is where the settings are

_json_encoder: type[json.JSONEncoder] | None = None
_json_decoder: type[json.JSONDecoder] | None = None


def set_json_encoder(encoder: type[json.JSONEncoder]) -> None:
    global _json_encoder

    if not (isinstance(encoder, type) and issubclass(encoder, json.JSONEncoder)):
        raise TypeError("Parameter 'encoder' must be a type of JSONEncoder.")

    _json_encoder = encoder


def set_json_decoder(decoder: type[json.JSONDecoder]) -> None:
    global _json_decoder

    if not (isinstance(decoder, type) and issubclass(decoder, json.JSONDecoder)):
        raise TypeError("Parameter 'decoder' must be a type of JSONDecoder.")

    _json_decoder = decoder


def initialize() -> Path | None:
    """Loads the settings, or creates default ones at the first start. If the file is
    damaged, it is renamed and default settings are used. Returns the path of
    the damaged file in this case."""

    global settings

    damaged_path = None
    if constants.settings_path.exists():
        try:
            load()
        except Exception:
            logging.exception("UserSettings are damaged, using default settings")
        else:
            return None
        damaged_path = _rename_damaged_file()

    settings = UserSettings()
    constants.backups_directory.mkdir(parents=True, exist_ok=True)
    settings.backup_paths = [constants.backups_directory]
    if damaged_path != constants.settings_path:
        save()
    return damaged_path


def _rename_damaged_file() -> Path:
    path = constants.settings_path
    timestamp = datetime.now(settings.time_zone).strftime(constants.TIMESTAMP_FORMAT)
    damaged_path = path.with_name(f"{path.stem}_damaged_{timestamp}{path.suffix}")
    try:
        path.replace(damaged_path)
    except OSError:
        logging.exception(f"Failed to rename {path}")
        return path
    return damaged_path


def load() -> None:
    global settings

    with constants.settings_path.open(encoding="UTF-8") as file:
        logging.debug(f"Loading UserSettings: {constants.settings_path}")
        loaded_settings = json.load(file, cls=_json_decoder)
        if not isinstance(loaded_settings, UserSettings):
            raise TypeError("The file does not contain UserSettings.")
        settings = loaded_settings
        logging.info(f"UserSettings loaded: {constants.settings_path}")


def save() -> None:
    constants.settings_path.parent.mkdir(parents=True, exist_ok=True)
    logging.debug(f"Saving UserSettings: {constants.settings_path}")
    text = json.dumps(settings, cls=_json_encoder)
    write_atomically(constants.settings_path, text.encode("UTF-8"))
    logging.info(f"UserSettings saved: {constants.settings_path}")
