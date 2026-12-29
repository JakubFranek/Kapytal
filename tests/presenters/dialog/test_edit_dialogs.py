from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any
lazy from collections.abc import Sequence

import pytest
from PyQt6.QtWidgets import QDialogButtonBox, QWidget
from src.models.model_objects.attributes import CategoryType
from src.models.model_objects.cash_objects import CashTransactionType
from src.models.model_objects.security_objects import SecurityTransactionType
from src.models.record_keeper import RecordKeeper
from src.models.user_settings import user_settings
from src.presenters.dialog import (
    cash_transaction_dialog_presenter,
    cash_transfer_dialog_presenter,
    security_transaction_dialog_presenter,
    security_transfer_dialog_presenter,
)
from src.views.base_classes.custom_dialog import CustomDialog
lazy from pytestqt.qtbot import QtBot

DATETIME = datetime(2024, 1, 1, tzinfo=user_settings.settings.time_zone)
PRESENTERS = {
    "cash_transactions": (
        cash_transaction_dialog_presenter,
        cash_transaction_dialog_presenter.CashTransactionDialogPresenter,
    ),
    "cash_transfers": (
        cash_transfer_dialog_presenter,
        cash_transfer_dialog_presenter.CashTransferDialogPresenter,
    ),
    "security_transactions": (
        security_transaction_dialog_presenter,
        security_transaction_dialog_presenter.SecurityTransactionDialogPresenter,
    ),
    "security_transfers": (
        security_transfer_dialog_presenter,
        security_transfer_dialog_presenter.SecurityTransferDialogPresenter,
    ),
}


@pytest.fixture
def record_keeper() -> RecordKeeper:
    rk = RecordKeeper()
    rk.add_currency("CZK", 2)
    rk.add_currency("EUR", 2)
    rk.add_currency("JPY", 0)
    for name, code in (("A", "CZK"), ("B", "CZK"), ("E", "EUR"), ("J", "JPY")):
        rk.add_cash_account(name, code, 10_000, "")
    for name in ("X", "Y", "Z"):
        rk.add_security_account(name)
    for name, code in (("One", "CZK"), ("Two", "CZK"), ("Three", "EUR")):
        rk.add_security(name, name, "ETF", code, 2)
    rk.add_category("Food", CategoryType.EXPENSE)

    dates = (DATETIME + timedelta(days=i) for i in range(100))

    for account, amount in (("A", 100), ("A", 200), ("B", 100), ("E", 50)):
        rk.add_cash_transaction(
            f"in {account} {amount}",
            next(dates),
            CashTransactionType.EXPENSE,
            account,
            "Shop",
            [("Food", Decimal(amount))],
            [],
        )
    for sender, recipient, sent, received in (
        ("A", "B", 100, 100),
        ("A", "B", 200, 200),
        ("A", "B", 100, 100),
        ("B", "A", 100, 100),
        ("A", "E", 250, 10),
        ("E", "A", 10, 250),
    ):
        rk.add_cash_transfer(
            f"{sender}{recipient} {sent}",
            next(dates),
            sender,
            recipient,
            sent,
            received,
        )
    for security, shares, price, security_account, cash_account in (
        ("One", 10, 5, "X", "A"),
        ("One", 20, 6, "X", "A"),
        ("One", 10, 5, "Y", "A"),
        ("One", 10, 5, "X", "B"),
        ("Two", 10, 5, "X", "A"),
        ("Three", 10, 5, "X", "E"),
    ):
        rk.add_security_transaction(
            f"{security} {shares} {security_account}{cash_account}",
            next(dates),
            SecurityTransactionType.BUY,
            security,
            shares,
            price,
            security_account,
            cash_account,
        )
    for security, shares, sender, recipient in (
        ("One", 1, "X", "Y"),
        ("One", 2, "X", "Y"),
        ("One", 1, "Y", "Z"),
        ("Two", 1, "X", "Y"),
    ):
        rk.add_security_transfer(
            f"{security} {shares} {sender}{recipient}",
            next(dates),
            security,
            shares,
            sender,
            recipient,
        )
    return rk


class Editor:
    """Opens the real dialog for the given transactions, without blocking."""

    def __init__(
        self, parent: QWidget, record_keeper: RecordKeeper, monkeypatch: Any
    ) -> None:
        self.errors: list[object] = []
        self.record_keeper = record_keeper
        self._parent = parent
        monkeypatch.setattr(CustomDialog, "exec", lambda _: None, raising=False)
        for module, _ in PRESENTERS.values():
            for name in ("handle_exception", "display_error_message"):
                monkeypatch.setattr(
                    module, name, lambda error, **_: self.errors.append(error)
                )

    def open(self, kind: str, indices: Sequence[int]) -> Any:
        transactions = [getattr(self.record_keeper, kind)[i] for i in indices]
        self._presenter = PRESENTERS[kind][1](self._parent, self.record_keeper)
        self._presenter.run_edit_dialog(transactions)
        return self._presenter._dialog

    def click_ok(self) -> None:
        box = self._presenter._dialog.buttonBox
        for button in box.buttons():
            if box.buttonRole(button) == QDialogButtonBox.ButtonRole.AcceptRole:
                button.click()
                return


@pytest.fixture
def editor(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch, record_keeper: RecordKeeper
) -> Editor:
    parent = QWidget()
    qtbot.add_widget(parent)
    return Editor(parent, record_keeper, monkeypatch)


def _serialize(record_keeper: RecordKeeper) -> list[dict[str, Any]]:
    transactions = record_keeper.serialize(lambda _: None)["transactions"]
    return sorted(transactions, key=lambda transaction: transaction["uuid"])


@pytest.mark.parametrize(
    ("kind", "indices"),
    [
        pytest.param("cash_transactions", (0, 1), id="cash-same_account"),
        pytest.param("cash_transactions", (0, 2), id="cash-other_account"),
        pytest.param("cash_transactions", (0, 3), id="cash-other_currency"),
        pytest.param("cash_transfers", (0, 2), id="transfer-same_amounts"),
        pytest.param("cash_transfers", (0, 1), id="transfer-other_amounts"),
        pytest.param("cash_transfers", (0, 3), id="transfer-swapped"),
        pytest.param("cash_transfers", (0, 4), id="transfer-other_recipient"),
        pytest.param("cash_transfers", (3, 5), id="transfer-other_sender"),
        pytest.param("cash_transfers", (0, 5), id="transfer-other_currencies"),
        pytest.param("security_transactions", (0, 1), id="trade-other_shares"),
        pytest.param("security_transactions", (0, 2), id="trade-other_account"),
        pytest.param("security_transactions", (0, 3), id="trade-other_cash_account"),
        pytest.param("security_transactions", (0, 4), id="trade-other_security"),
        pytest.param("security_transactions", (0, 5), id="trade-other_currency"),
        pytest.param("security_transfers", (0, 1), id="shares-same_accounts"),
        pytest.param("security_transfers", (0, 2), id="shares-other_accounts"),
        pytest.param("security_transfers", (0, 3), id="shares-other_security"),
    ],
)
def test_edit_description_of_several(
    editor: Editor, kind: str, indices: tuple[int, ...]
) -> None:
    """Empty fields keep the current values, so only the description is changed."""

    expected = _serialize(editor.record_keeper)
    edited = {str(getattr(editor.record_keeper, kind)[i].uuid) for i in indices}
    for transaction in expected:
        if transaction["uuid"] in edited:
            transaction["description"] = "New"

    dialog = editor.open(kind, indices)
    dialog.description = "New"
    editor.click_ok()

    assert editor.errors == []
    assert _serialize(editor.record_keeper) == expected


def test_edit_description_of_transfers_with_many_decimals(editor: Editor) -> None:
    """An amount shared by transfers to different accounts is not rounded."""

    amount = Decimal("0.12345678")
    record_keeper = editor.record_keeper
    record_keeper.add_currency("BTC", 8)
    for name in ("P", "Q", "R"):
        record_keeper.add_cash_account(name, "BTC", 1, "")
    for recipient in ("Q", "R"):
        record_keeper.add_cash_transfer("", DATETIME, "P", recipient, amount, amount)

    dialog = editor.open("cash_transfers", (-2, -1))
    dialog.description = "New"
    editor.click_ok()

    assert editor.errors == []
    for transfer in record_keeper.cash_transfers[-2:]:
        assert transfer.description == "New"
        assert transfer.amount_sent.value_rounded == amount
        assert transfer.amount_received.value_rounded == amount


@pytest.mark.parametrize("indices", [(4,), (0, 1), (0, 5)])
def test_swap_accounts_of_cash_transfer(
    editor: Editor, indices: tuple[int, ...]
) -> None:
    """Swapping twice changes nothing, also if amounts or accounts are empty."""

    dialog = editor.open("cash_transfers", indices)
    names = ("sender_path", "recipient_path", "amount_sent", "amount_received")
    original = [getattr(dialog, name) for name in names]

    dialog._swap_accounts()
    sender, recipient, sent, received = original
    assert [getattr(dialog, name) for name in names] == [
        recipient,
        sender,
        received,
        sent,
    ]

    dialog._swap_accounts()
    assert [getattr(dialog, name) for name in names] == original


def test_swap_does_not_round_amounts(editor: Editor) -> None:
    """The decimals of the new currency are set before the amount."""

    dialog = editor.open("cash_transfers", (4,))
    dialog.recipient_path = "J"
    dialog.amount_sent = Decimal("1000.55")
    dialog.amount_received = Decimal(6500)

    dialog._swap_accounts()

    assert dialog.amount_sent == 6500
    assert dialog.amount_received == Decimal("1000.55")


@pytest.mark.parametrize("indices", [(0,), (0, 0)])
def test_swap_accounts_of_security_transfer(
    editor: Editor, indices: tuple[int, ...]
) -> None:
    """Swapping works with one and with several transfers."""

    dialog = editor.open("security_transfers", indices)

    dialog._swap_accounts()

    assert (dialog.sender_path, dialog.recipient_path) == ("Y", "X")


def test_swap_empty_accounts_of_security_transfers(editor: Editor) -> None:
    """Empty accounts stay empty."""

    dialog = editor.open("security_transfers", (0, 2))

    dialog._swap_accounts()

    assert (dialog.sender_path, dialog.recipient_path) == (None, None)


@pytest.mark.parametrize("name", ["shares", "price", "total"])
@pytest.mark.parametrize("fixed", ["shares", "price", "total"])
def test_lower_amounts_of_security_transactions_to_zero(
    editor: Editor, name: str, fixed: str
) -> None:
    """At zero, the box shows "Keep current values", which is not a number."""

    dialog = editor.open("security_transactions", (0, 0))
    boxes = {
        "shares": dialog.sharesDoubleSpinBox,
        "price": dialog.priceDoubleSpinBox,
        "total": dialog.totalDoubleSpinBox,
    }
    boxes[fixed].setValue(20)

    boxes[name].setValue(0)
    dialog._focus_changed(boxes[name], None)

    assert boxes[name].text() == "Keep current values"
    assert boxes["total"].value() == 0


def test_lower_amount_of_split_cash_transaction_to_zero(editor: Editor) -> None:
    """A single transaction has no other values to keep, so zero stays a number."""

    dialog = editor.open("cash_transactions", (0,))
    dialog.category_amount_pairs = [("Food", Decimal(60)), ("Fun", Decimal(40))]
    dialog.tag_amount_pairs = [("Tag", Decimal(50))]

    dialog.amountDoubleSpinBox.setValue(0)
    dialog._add_split_category_row()
    dialog._add_split_tag_row()
    dialog._tag_rows[0].action50pct.trigger()

    assert dialog.amount == 0
    assert [amount for _, amount in dialog.category_amount_pairs] == [0, 0, 0]

    dialog.amountDoubleSpinBox.setValue(90)
    assert [amount for _, amount in dialog.category_amount_pairs] == [30, 30, 30]
