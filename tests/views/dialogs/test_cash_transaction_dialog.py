from decimal import Decimal
from pathlib import Path
lazy from collections.abc import Callable

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QDialogButtonBox, QWidget
from src.models.model_objects.cash_objects import CashAccount
from src.models.model_objects.currency_objects import Currency
from src.utilities import constants
from src.views import icons
from src.views.dialogs.cash_transaction_dialog import CashTransactionDialog, EditMode
lazy from PyQt6.QtWidgets import QApplication, QDoubleSpinBox
lazy from pytestqt.qtbot import QtBot


@pytest.fixture(autouse=True)
def _icons(qapp: QApplication) -> None:
    del qapp  # icons can be created only when a QApplication exists
    constants.set_app_root_path(Path(__file__).resolve().parents[3])
    icons.setup()


@pytest.fixture
def make_dialog(qtbot: QtBot) -> Callable[[EditMode], CashTransactionDialog]:
    parent = QWidget()
    qtbot.add_widget(parent)

    def _make_dialog(edit_mode: EditMode) -> CashTransactionDialog:
        currency = Currency("CZK", 2)
        account = CashAccount("Account", currency, currency.zero_amount, "")
        dialog = CashTransactionDialog(
            parent, [account], [], [], ["A", "B", "C"], [], [], edit_mode=edit_mode
        )
        dialog.account_path = "Account"
        dialog.show()
        return dialog

    return _make_dialog


def _type(qtbot: QtBot, spin_box: QDoubleSpinBox, text: str) -> None:
    """Replaces the number like a user, who selects it and types a new one."""

    spin_box.selectAll()
    qtbot.keyClicks(spin_box, text.replace(".", spin_box.locale().decimalPoint()))
    qtbot.keyClick(spin_box, Qt.Key.Key_Return)


@pytest.mark.parametrize(
    ("total", "expected"), [("200", 60), ("65", 60), ("50", 50), ("100", 60)]
)
def test_changing_total_keeps_split_tags(
    make_dialog: Callable[[EditMode], CashTransactionDialog],
    qtbot: QtBot,
    total: str,
    expected: int,
) -> None:
    """Digits typed on the way to the final total must not limit the tag amounts. A tag
    is lowered only if it would be larger than the final total."""

    dialog = make_dialog(EditMode.EDIT_SINGLE)
    dialog.amount = Decimal(100)
    dialog.tag_amount_pairs = [("Food", Decimal(60)), ("Fun", Decimal(5))]

    _type(qtbot, dialog.amountDoubleSpinBox, total)

    assert dialog.amount == Decimal(total)
    assert dialog.tag_amount_pairs == (("Food", expected), ("Fun", 5))


@pytest.mark.parametrize(
    ("total", "expected"),
    [
        ("200", ("120", "50", "30")),
        ("50", ("30", "12.5", "7.5")),
        ("100.01", ("60.01", "25", "15")),
    ],
)
def test_changing_total_keeps_proportions_of_split_categories(
    make_dialog: Callable[[EditMode], CashTransactionDialog],
    qtbot: QtBot,
    total: str,
    expected: tuple[str, ...],
) -> None:
    """The split made by the user is not replaced with equal parts."""

    dialog = make_dialog(EditMode.EDIT_SINGLE)
    pairs = [("A", Decimal(60)), ("B", Decimal(25)), ("C", Decimal(15))]
    dialog.category_amount_pairs = pairs

    _type(qtbot, dialog.amountDoubleSpinBox, total)

    amounts = [amount or 0 for _, amount in dialog.category_amount_pairs or ()]
    assert amounts == [Decimal(amount) for amount in expected]
    assert sum(amounts) == Decimal(total)


def test_first_total_is_split_equally(
    make_dialog: Callable[[EditMode], CashTransactionDialog], qtbot: QtBot
) -> None:
    """Categories split before the total is entered have no proportions to keep."""

    dialog = make_dialog(EditMode.ADD)
    dialog._split_categories(user=True)

    _type(qtbot, dialog.amountDoubleSpinBox, "100")

    amounts = [amount for _, amount in dialog.category_amount_pairs or ()]
    assert amounts == [50, 50]


def test_ok_uses_the_typed_total(
    make_dialog: Callable[[EditMode], CashTransactionDialog], qtbot: QtBot
) -> None:
    """Clicking a button does not take the focus from the box on every system."""

    dialog = make_dialog(EditMode.EDIT_SINGLE)
    dialog.category_amount_pairs = [("A", Decimal(60)), ("B", Decimal(40))]
    dialog.amountDoubleSpinBox.selectAll()
    qtbot.keyClicks(dialog.amountDoubleSpinBox, "200")
    pairs = []
    dialog.signal_do_and_close.connect(
        lambda: pairs.extend(dialog.category_amount_pairs or ())
    )

    button = next(
        button
        for button in dialog.buttonBox.buttons()
        if dialog.buttonBox.buttonRole(button) == QDialogButtonBox.ButtonRole.AcceptRole
    )
    button.click()

    assert pairs == [("A", 120), ("B", 80)]
