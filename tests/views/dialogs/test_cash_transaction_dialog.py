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
lazy from src.views.widgets.split_category_row_widget import SplitCategoryRowWidget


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


def _get_split_amounts(dialog: CashTransactionDialog) -> list[Decimal]:
    return [row.amount for row in dialog._split_category_rows]


def _split_into(
    dialog: CashTransactionDialog, n_rows: int
) -> list[SplitCategoryRowWidget]:
    dialog._split_categories(user=True)
    for _ in range(n_rows - 2):
        dialog._add_split_category_row()
    return dialog._split_category_rows


def test_edited_category_amount_is_kept_after_a_row_is_removed(
    make_dialog: Callable[[EditMode], CashTransactionDialog],
) -> None:
    """The amount typed last always stays. The amounts typed before it are adjusted."""

    dialog = make_dialog(EditMode.EDIT_SINGLE)
    dialog.amount = Decimal(100)
    first, second, third = _split_into(dialog, 3)
    first.double_spin_box.setValue(20)
    second.double_spin_box.setValue(30)
    dialog._remove_split_category_row(third)

    first.double_spin_box.setValue(70)

    assert _get_split_amounts(dialog) == [70, 30]
    second.double_spin_box.setValue(60)
    assert _get_split_amounts(dialog) == [40, 60]


def test_most_recently_edited_category_amounts_are_kept(
    make_dialog: Callable[[EditMode], CashTransactionDialog],
) -> None:
    """If a third amount is typed in three rows, the oldest one is adjusted."""

    dialog = make_dialog(EditMode.EDIT_SINGLE)
    dialog.amount = Decimal(100)
    first, second, third = _split_into(dialog, 3)
    first.double_spin_box.setValue(20)
    second.double_spin_box.setValue(30)
    first.double_spin_box.setValue(10)

    third.double_spin_box.setValue(25)

    assert _get_split_amounts(dialog) == [10, 65, 25]


@pytest.mark.parametrize("total", ["0.03", "0.04", "100", "200", "0.05"])
def test_split_amounts_add_up_to_the_total(
    make_dialog: Callable[[EditMode], CashTransactionDialog], total: str
) -> None:
    """Amounts are rounded down, because the first row cannot go below zero to make up
    for the other ones."""

    dialog = make_dialog(EditMode.EDIT_SINGLE)
    dialog.amount = Decimal(total)
    last_row = _split_into(dialog, 5)[-1]
    assert sum(_get_split_amounts(dialog)) == Decimal(total)

    last_row.double_spin_box.setValue(0.01)
    assert sum(_get_split_amounts(dialog)) == Decimal(total)
    assert last_row.amount == Decimal("0.01")

    dialog._add_split_category_row()
    dialog.amountDoubleSpinBox.setValue(0.02)
    assert sum(_get_split_amounts(dialog)) == Decimal("0.02")


def test_button_of_last_split_tag_says_undo_split(
    make_dialog: Callable[[EditMode], CashTransactionDialog],
) -> None:
    """The button of the only split Tag keeps the Tag, so it must not say Remove."""

    dialog = make_dialog(EditMode.EDIT_SINGLE)
    dialog.amount = Decimal(100)
    dialog.tag_amount_pairs = [("Food", Decimal(60))]
    rows = dialog._split_tag_rows
    row = rows[0]
    assert row.remove_tool_button.toolTip() == "Undo split"

    dialog._add_split_tag_row()
    assert [row.remove_tool_button.toolTip() for row in rows] == [
        "Remove",
        "Remove",
    ]

    rows[1].actionRemove_Row.trigger()
    assert row.remove_tool_button.toolTip() == "Undo split"
    row.actionRemove_Row.trigger()
    assert dialog.tag_amount_pairs == (("Food", Decimal(100)),)


def test_changing_amount_of_several_transactions_with_one_split_tag(
    make_dialog: Callable[[EditMode], CashTransactionDialog], qtbot: QtBot
) -> None:
    """The row of the only split tag stays, although it has no button for splitting."""

    dialog = make_dialog(EditMode.EDIT_MULTIPLE)
    dialog.amount = Decimal(100)
    dialog.tag_amount_pairs = [("Food", Decimal(60))]

    _type(qtbot, dialog.amountDoubleSpinBox, "200")

    assert dialog.amount == 200
    assert dialog.tag_amount_pairs == (("Food", 60),)
