import json
import shutil
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given
from src.models.json.custom_json_decoder import CustomJSONDecoder
from src.models.json.custom_json_encoder import CustomJSONEncoder
from src.models.user_settings.user_settings_class import UserSettings
from tests.models.test_assets.composites import everything_except


def test_user_settings_import() -> None:
    from src.models.user_settings import user_settings, user_settings_class

    assert isinstance(user_settings.settings, user_settings_class.UserSettings)
    assert user_settings._json_decoder is None
    assert user_settings._json_encoder is None


def test_user_settings_set_json_encoder() -> None:
    from src.models.user_settings import user_settings

    user_settings.set_json_encoder(CustomJSONEncoder)

    assert user_settings._json_encoder == CustomJSONEncoder


@given(encoder=everything_except(type(json.JSONEncoder)))
def test_user_settings_set_json_encoder_invalid_type(encoder: Any) -> None:
    from src.models.user_settings import user_settings

    with pytest.raises(TypeError, match=r"JSONEncoder"):
        user_settings.set_json_encoder(encoder)


def test_user_settings_set_json_decoder() -> None:
    from src.models.user_settings import user_settings

    user_settings.set_json_decoder(CustomJSONDecoder)

    assert user_settings._json_decoder == CustomJSONDecoder


@given(decoder=everything_except(type(json.JSONDecoder)))
def test_user_settings_set_json_decoder_invalid_type(decoder: Any) -> None:
    from src.models.user_settings import user_settings

    with pytest.raises(TypeError, match=r"JSONDecoder"):
        user_settings.set_json_decoder(decoder)


def test_user_settings_set_path_save_load() -> None:
    from src.models.user_settings import user_settings
    from src.utilities import constants

    this_dir = Path(__file__).resolve().parent
    test_dir = this_dir / "Test Directory"
    test_dir.mkdir(exist_ok=True)
    settings_path = test_dir / "user_settings.json"
    constants.settings_path = settings_path

    user_settings.set_json_encoder(CustomJSONEncoder)
    user_settings.set_json_decoder(CustomJSONDecoder)
    previous = user_settings.settings
    saved = UserSettings()
    saved.backups_max_size_bytes = 123_456
    saved.exchange_rate_decimals = 7
    user_settings.settings = saved
    try:
        user_settings.save()
        user_settings.settings = UserSettings()
        user_settings.load()
        loaded = user_settings.settings
    finally:
        user_settings.settings = previous

    assert settings_path.exists()
    assert loaded is not saved
    assert loaded.serialize() == saved.serialize()

    shutil.rmtree(test_dir)
