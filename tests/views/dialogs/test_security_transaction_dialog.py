from decimal import Decimal
lazy from collections.abc import Callable

import pytest
from PyQt6.QtWidgets import QWidget
from src.models.model_objects.currency_objects import Currency
from src.models.model_objects.security_objects import Security
from src.views.dialogs.security_transaction_dialog import (
    EditMode,
    SecurityTransactionDialog,
)
lazy from pytestqt.qtbot import QtBot


@pytest.fixture
def make_dialog(qtbot: QtBot) -> Callable[[int], SecurityTransactionDialog]:
    parent = QWidget()
    qtbot.add_widget(parent)

    def _make_dialog(shares_decimals: int) -> SecurityTransactionDialog:
        security = Security("World", "WRLD", "ETF", Currency("EUR", 2), shares_decimals)
        dialog = SecurityTransactionDialog(
            parent, [security], [], [], [], [], edit_mode=EditMode.ADD
        )
        dialog.set_shares_decimals(shares_decimals)
        dialog.totalDoubleSpinBox.setDecimals(2)
        return dialog

    return _make_dialog


def _leave_boxes(dialog: SecurityTransactionDialog) -> None:
    dialog._focus_changed(dialog.priceDoubleSpinBox, dialog.buttonBox)


@pytest.mark.parametrize(
    ("shares", "price", "total"), [(3, "1.2345", "3.7"), (1, "0.0041", "0")]
)
def test_typed_price_is_kept(
    make_dialog: Callable[[int], SecurityTransactionDialog],
    shares: int,
    price: str,
    total: str,
) -> None:
    """If the shares and the price are typed, the total is calculated. The price must
    not be calculated back from the rounded total."""

    dialog = make_dialog(0)
    dialog.sharesDoubleSpinBox.setValue(shares)
    dialog.priceDoubleSpinBox.setValue(float(price))

    _leave_boxes(dialog)

    assert dialog.shares == shares
    assert dialog.amount_per_share == Decimal(price)
    assert dialog._total == Decimal(total)


def test_price_is_calculated_from_typed_shares_and_total(
    make_dialog: Callable[[int], SecurityTransactionDialog],
) -> None:
    """If the shares and the total are typed, the price is calculated."""

    dialog = make_dialog(0)
    dialog.sharesDoubleSpinBox.setValue(3)
    dialog.totalDoubleSpinBox.setValue(10)

    _leave_boxes(dialog)

    assert dialog.amount_per_share == Decimal("3.3333")
    assert dialog._total == 10


@pytest.mark.parametrize(
    ("shares_decimals", "price", "shares", "expected_price"),
    [(4, "30", "3.3333", "30"), (0, "25", "4", "25"), (0, "30", "3", "33.3333")],
)
def test_shares_are_calculated_from_typed_price_and_total(
    make_dialog: Callable[[int], SecurityTransactionDialog],
    shares_decimals: int,
    price: str,
    shares: str,
    expected_price: str,
) -> None:
    """If the price and the total are typed, the shares are calculated. The price is
    changed only if the rounded shares do not give the total."""

    dialog = make_dialog(shares_decimals)
    dialog.priceDoubleSpinBox.setValue(float(price))
    dialog.totalDoubleSpinBox.setValue(100)

    _leave_boxes(dialog)

    assert dialog.shares == Decimal(shares)
    assert dialog.amount_per_share == Decimal(expected_price)
    assert dialog._total == 100
