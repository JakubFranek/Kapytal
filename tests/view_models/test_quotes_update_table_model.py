from unittest.mock import Mock

import pytest
from PyQt6.QtCore import Qt
from src.view_models.quotes_update_table_model import QuotesUpdateTableModel
from src.views import icons
from tests.view_models.get_rows import get_headers, get_rows
lazy from pytestqt.modeltest import ModelTester
lazy from src.models.record_keeper import RecordKeeper


def _get_model(record_keeper: RecordKeeper) -> QuotesUpdateTableModel:
    model = QuotesUpdateTableModel(Mock())
    model.load_data(
        [
            (record_keeper.exchange_rates[0], "01.03.2024", "26"),
            (record_keeper.securities[0], "Loading", "..."),
        ]
    )
    return model


def test_contents(record_keeper: RecordKeeper, qtmodeltester: ModelTester) -> None:
    """Securities are shown by their symbol. One row can be replaced later."""

    model = _get_model(record_keeper)
    exchange_rate, security = model.items
    assert get_headers(model) == ["Item", "Latest Quote", "Latest Date"]
    rows = [["EUR/CZK", "26", "01.03.2024"], ["WRLD", "...", "Loading"]]
    assert get_rows(model) == rows
    assert get_rows(model, Qt.ItemDataRole.DecorationRole) == [
        [icons.exchange_rate, None, None],
        [icons.security, None, None],
    ]
    qtmodeltester.check(model)

    changed = Mock()
    model.dataChanged.connect(
        lambda first, last: changed(first.row(), first.column(), last.column())
    )
    model.load_single_data((security, "02.03.2024", "12"))
    changed.assert_called_once_with(1, 0, 2)
    assert get_rows(model) == [rows[0], ["WRLD", "12", "02.03.2024"]]

    model.load_data([(exchange_rate, "", "")])
    with pytest.raises(ValueError, match="not found"):
        model.load_single_data((security, "", ""))


def test_check_state(record_keeper: RecordKeeper) -> None:
    """A click changes the checked items and is announced once."""

    def click(row: int, state: Qt.CheckState) -> None:
        index = model.index(row, 0)
        assert model.flags(index) & Qt.ItemFlag.ItemIsUserCheckable
        model.setData(index, state.value, Qt.ItemDataRole.CheckStateRole)

    model = _get_model(record_keeper)
    exchange_rate, security = model.items
    observer = Mock()
    model.event_checked_items_changed.append(observer)

    checked, unchecked = Qt.CheckState.Checked, Qt.CheckState.Unchecked
    model.load_checked_items([security])
    assert observer.call_count == 1
    assert model.checked_items == (security,)
    states = [[unchecked, None, None], [checked, None, None]]
    assert get_rows(model, Qt.ItemDataRole.CheckStateRole) == states

    changed_rows: list[int] = []
    model.dataChanged.connect(lambda index, _: changed_rows.append(index.row()))
    click(0, checked)
    click(0, checked)
    assert observer.call_count == 2
    assert model.checked_items == (exchange_rate, security)
    click(1, unchecked)
    assert observer.call_count == 3
    assert model.checked_items == (exchange_rate,)
    assert changed_rows == [0, 1]
