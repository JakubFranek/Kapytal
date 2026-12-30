"""Fixtures for tests which need Qt. Import them in the conftest.py of a folder."""

import gc
from pathlib import Path
lazy from collections.abc import Generator

import pytest
from src.presenters.utilities.event import Event
from src.utilities import constants
from src.views import icons
lazy from PyQt6.QtWidgets import QApplication


@pytest.fixture(autouse=True)
def _icons(qapp: QApplication) -> None:
    del qapp  # icons can be created only when a QApplication exists
    constants.set_app_root_path(Path(__file__).resolve().parents[1])
    icons.setup()


@pytest.fixture(autouse=True)
def _isolated_events() -> Generator[None]:
    """Removes observers added by the test, because most Events of presenters are
    class attributes and would keep them for the following tests."""

    events = [obj for obj in gc.get_objects() if isinstance(obj, Event)]
    observers = [list(event) for event in events]
    yield
    for event, original in zip(events, observers, strict=True):
        event[:] = original
