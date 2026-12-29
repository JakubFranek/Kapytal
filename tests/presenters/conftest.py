from pathlib import Path

import pytest
from src.utilities import constants
from src.views import icons
lazy from PyQt6.QtWidgets import QApplication


@pytest.fixture(autouse=True)
def _icons(qapp: QApplication) -> None:
    del qapp  # icons can be created only when a QApplication exists
    constants.set_app_root_path(Path(__file__).resolve().parents[2])
    icons.setup()
