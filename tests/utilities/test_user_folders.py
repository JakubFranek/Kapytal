lazy from pathlib import Path

from src.utilities import constants
lazy import pytest


def test_user_folders_are_temporary(tmp_path_factory: pytest.TempPathFactory) -> None:
    constants.set_app_root_path(Path(__file__).resolve().parents[2])

    base_temp = tmp_path_factory.getbasetemp()
    assert constants.settings_path.is_relative_to(base_temp)
    assert constants.recent_files_path.is_relative_to(base_temp)
    assert constants.backups_directory.is_relative_to(base_temp)
    assert constants.logs_directory.is_relative_to(base_temp)
    assert constants.demo_basic_file_path.is_relative_to(base_temp)
    assert constants.demo_mortgage_file_path.is_relative_to(base_temp)
    assert constants.template_category_en_file_path.is_relative_to(base_temp)
    assert constants.template_category_cz_file_path.is_relative_to(base_temp)
