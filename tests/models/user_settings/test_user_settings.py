import json
import runpy
from typing import Any

import pytest
from hypothesis import given
from src.models.json.custom_json_decoder import CustomJSONDecoder
from src.models.json.custom_json_encoder import CustomJSONEncoder
from src.models.user_settings import user_settings
from src.models.user_settings.user_settings_class import UserSettings
from src.utilities import constants
from tests.models.test_assets.composites import everything_except


@pytest.fixture(autouse=True)
def _restore_globals(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("settings", "_json_encoder", "_json_decoder"):
        monkeypatch.setattr(user_settings, name, getattr(user_settings, name))


def test_user_settings_import() -> None:
    """A new copy of the module is not affected by other tests."""

    module = runpy.run_path(user_settings.__file__)

    assert isinstance(module["settings"], UserSettings)
    assert module["_json_decoder"] is None
    assert module["_json_encoder"] is None


def test_user_settings_set_json_encoder() -> None:
    user_settings.set_json_encoder(CustomJSONEncoder)

    assert user_settings._json_encoder == CustomJSONEncoder


@given(encoder=everything_except(type(json.JSONEncoder)))
def test_user_settings_set_json_encoder_invalid_type(encoder: Any) -> None:
    with pytest.raises(TypeError, match=r"JSONEncoder"):
        user_settings.set_json_encoder(encoder)


def test_user_settings_set_json_decoder() -> None:
    user_settings.set_json_decoder(CustomJSONDecoder)

    assert user_settings._json_decoder == CustomJSONDecoder


@given(decoder=everything_except(type(json.JSONDecoder)))
def test_user_settings_set_json_decoder_invalid_type(decoder: Any) -> None:
    with pytest.raises(TypeError, match=r"JSONDecoder"):
        user_settings.set_json_decoder(decoder)


def test_user_settings_set_path_save_load() -> None:
    user_settings.set_json_encoder(CustomJSONEncoder)
    user_settings.set_json_decoder(CustomJSONDecoder)
    saved = UserSettings()
    saved.backups_max_size_bytes = 123_456
    saved.exchange_rate_decimals = 7
    user_settings.settings = saved
    user_settings.save()
    user_settings.settings = UserSettings()
    user_settings.load()
    loaded = user_settings.settings

    assert constants.settings_path.exists()
    assert loaded is not saved
    assert loaded.serialize() == saved.serialize()


@pytest.mark.parametrize(
    "text", ["", "{", "[]", "{}", '{"datatype": "UserSettings"}', "\0\0\0"]
)
def test_damaged_settings(text: str) -> None:
    """The app starts with default settings, and the damaged file is kept."""

    user_settings.set_json_encoder(CustomJSONEncoder)
    user_settings.set_json_decoder(CustomJSONDecoder)
    path = constants.settings_path
    path.write_text(text)

    damaged_path = user_settings.initialize()

    assert damaged_path is not None
    assert damaged_path.parent == path.parent
    assert damaged_path.read_text() == text
    assert user_settings.settings.backup_paths == (constants.backups_directory,)
    assert user_settings.initialize() is None  # the next start is normal
    assert user_settings.settings.backup_paths == (constants.backups_directory,)


def test_unreadable_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """If the file cannot be moved either, it is not overwritten."""

    user_settings.set_json_encoder(CustomJSONEncoder)
    user_settings.set_json_decoder(CustomJSONDecoder)
    path = constants.settings_path
    path.write_text("damaged")

    def refuse(*_: Any) -> None:
        raise PermissionError

    monkeypatch.setattr(type(path), "replace", refuse)
    assert user_settings.initialize() == path
    assert path.read_text() == "damaged"


def test_first_start() -> None:
    """Default settings are saved if there are none yet."""

    user_settings.set_json_encoder(CustomJSONEncoder)
    user_settings.set_json_decoder(CustomJSONDecoder)
    assert user_settings.initialize() is None
    assert constants.settings_path.exists()
    assert constants.backups_directory.is_dir()


def test_user_settings_set_wrong_class() -> None:
    """Classes which are not an encoder or a decoder are refused."""

    encoder: Any = json.JSONEncoder
    decoder: Any = json.JSONDecoder
    with pytest.raises(TypeError, match="JSONEncoder"):
        user_settings.set_json_encoder(decoder)
    with pytest.raises(TypeError, match="JSONDecoder"):
        user_settings.set_json_decoder(encoder)
