from decimal import Decimal
from unittest.mock import Mock
lazy from collections.abc import Generator

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QWidget
from src.models.record_keeper import RecordKeeper
from src.models.transaction_filters.base_transaction_filter import FilterMode
from src.presenters.form.transaction_filter import transaction_filter_form_presenter
from src.presenters.form.transaction_filter.transaction_filter_form_presenter import (
    TransactionFilterFormPresenter,
)
lazy from PyQt6.QtWidgets import QDoubleSpinBox
lazy from pytestqt.qtbot import QtBot


@pytest.fixture
def handle_exception(monkeypatch: pytest.MonkeyPatch) -> Mock:
    mock = Mock()
    module = transaction_filter_form_presenter
    monkeypatch.setattr(module, "handle_exception", mock)
    # asked because Security Transfers do not have any cash amount
    monkeypatch.setattr(module, "ask_yes_no_cancel_question", lambda *_, **__: False)
    return mock


@pytest.fixture
def presenter(
    qtbot: QtBot, handle_exception: Mock
) -> Generator[TransactionFilterFormPresenter]:
    del handle_exception  # replaced, because it would block the test
    parent = QWidget()
    qtbot.add_widget(parent)
    record_keeper = RecordKeeper()
    record_keeper.add_currency("CZK", 2)
    presenter = TransactionFilterFormPresenter(parent, record_keeper, ())
    presenter.load_record_keeper(record_keeper)
    presenter.show_form()
    presenter._form.cash_amount_filter_mode = FilterMode.KEEP
    yield presenter
    del parent  # kept alive until now


def _type(qtbot: QtBot, spin_box: QDoubleSpinBox, text: str) -> None:
    spin_box.selectAll()
    qtbot.keyClicks(spin_box, text)
    qtbot.keyClick(spin_box, Qt.Key.Key_Return)


def _get_applied_range(
    presenter: TransactionFilterFormPresenter,
) -> tuple[Decimal, Decimal]:
    filter_ = presenter.transaction_filter.cash_amount_filter
    assert filter_.minimum is not None
    assert filter_.maximum is not None
    return filter_.minimum.value_rounded, filter_.maximum.value_rounded


def test_amount_boxes_are_independent(
    presenter: TransactionFilterFormPresenter, handle_exception: Mock, qtbot: QtBot
) -> None:
    """The minimum can be typed first, and retyping the maximum does not change it."""

    form = presenter._form
    _type(qtbot, form.cashAmountFilterMinimumDoubleSpinBox, "100")
    _type(qtbot, form.cashAmountFilterMaximumDoubleSpinBox, "500")
    _type(qtbot, form.cashAmountFilterMaximumDoubleSpinBox, "600")

    presenter._form_accepted()

    handle_exception.assert_not_called()
    assert _get_applied_range(presenter) == (100, 600)


def test_minimum_is_restored_when_reopened(
    presenter: TransactionFilterFormPresenter,
) -> None:
    """A smaller maximum which was not applied does not limit the restored minimum."""

    form = presenter._form
    form.cash_amount_filter_maximum = Decimal(500)
    form.cash_amount_filter_minimum = Decimal(100)
    presenter._form_accepted()

    presenter.show_form()
    form.cash_amount_filter_maximum = Decimal(50)
    form.close()
    presenter.show_form()

    assert form.cash_amount_filter_minimum == 100
    assert form.cash_amount_filter_maximum == 500


def test_minimum_above_maximum(
    presenter: TransactionFilterFormPresenter, handle_exception: Mock
) -> None:
    """The range is refused with a message, but does not matter in a disabled filter."""

    form = presenter._form
    form.cash_amount_filter_maximum = Decimal(50)
    form.cash_amount_filter_minimum = Decimal(100)

    presenter._form_accepted()

    handle_exception.assert_called_once()
    assert form.isVisible()

    handle_exception.reset_mock()
    form.cash_amount_filter_mode = FilterMode.OFF
    presenter._form_accepted()

    handle_exception.assert_not_called()
    assert not form.isVisible()
