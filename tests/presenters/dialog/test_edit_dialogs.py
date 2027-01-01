from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any
lazy from collections.abc import Sequence

import pytest
from PyQt6.QtWidgets import QDialogButtonBox, QDoubleSpinBox, QWidget
from src.models.model_objects.attributes import CategoryType
from src.models.model_objects.cash_objects import CashTransactionType
from src.models.model_objects.security_objects import SecurityTransactionType
from src.models.record_keeper import RecordKeeper
from src.models.user_settings import user_settings
from src.presenters.dialog import (
    cash_transaction_dialog_presenter,
    cash_transfer_dialog_presenter,
    refund_transaction_dialog_presenter,
    security_transaction_dialog_presenter,
    security_transfer_dialog_presenter,
)
from src.views.base_classes.custom_dialog import CustomDialog
lazy from pytestqt.qtbot import QtBot
lazy from src.models.base_classes.transaction import Transaction

DATETIME = datetime(2024, 1, 1, tzinfo=user_settings.settings.time_zone)
PRESENTERS: dict[str, tuple[Any, Any]] = {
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
    "refund_transactions": (
        refund_transaction_dialog_presenter,
        refund_transaction_dialog_presenter.RefundTransactionDialogPresenter,
    ),
}

# selections of transactions which have different fields in common
SEVERAL = [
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
]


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
        self._presenter: Any = None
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

    def add(self, kind: str, *args: Any) -> Any:
        self._presenter = PRESENTERS[kind][1](self._parent, self.record_keeper)
        self._presenter.run_add_dialog(*args)
        return self._presenter._dialog

    def duplicate(self, kind: str, transaction: Transaction) -> None:
        self._presenter = PRESENTERS[kind][1](self._parent, self.record_keeper)
        self._presenter.run_duplicate_dialog(transaction)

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


@pytest.mark.parametrize(("kind", "indices"), SEVERAL)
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


@pytest.fixture
def _more_transactions(record_keeper: RecordKeeper) -> None:
    """Adds transactions which use all fields of the dialogs."""

    date = DATETIME + timedelta(days=100)
    record_keeper.add_category("Food/Out")
    record_keeper.add_category("Fun", CategoryType.EXPENSE)
    categories = ("Food", "Food/Out", "Fun")

    def get_pairs(names: Sequence[str], *amounts: str) -> list[tuple[str, Decimal]]:
        return list(zip(names, map(Decimal, amounts), strict=True))

    for description in ("refunded", "split", "split"):
        record_keeper.add_cash_transaction(
            description,
            date,
            CashTransactionType.EXPENSE,
            "A",
            "Shop",
            get_pairs(categories, "60.10", "39.90", "50"),
            get_pairs(("All", "Part"), "150", "12.34"),
        )
    record_keeper.add_cash_transaction(
        "no decimals",
        date,
        CashTransactionType.EXPENSE,
        "J",
        "Shop",
        get_pairs(("Food",), "1234"),
        [],
    )
    refunded = next(
        transaction
        for transaction in record_keeper.cash_transactions
        if transaction.description == "refunded"
    )
    for days, account, payee, amounts, tag_amounts in (
        (1, "B", "Bank", ("10.10", "0", "50"), ("60.10", "5")),
        (2, "A", "Shop", ("1.10", "39.90", "0"), ("41", "1.34")),
    ):
        record_keeper.add_refund(
            "refund",
            date + timedelta(days=days),
            refunded.uuid,
            account,
            payee,
            get_pairs(categories, *amounts),
            get_pairs(("All", "Part"), *tag_amounts),
        )
    record_keeper.add_cash_transfer("", date, "A", "J", "12.34", 56, ["All"])
    for type_, price in (
        (SecurityTransactionType.BUY, "0.1234"),
        (SecurityTransactionType.SELL, "7"),
        (SecurityTransactionType.DIVIDEND, "0.05"),
    ):
        record_keeper.add_security_transaction(
            type_.name, date, type_, "One", "1.25", Decimal(price), "X", "A", ["All"]
        )
    record_keeper.add_security_transfer("", date, "One", "1.25", "X", "Y", ["Part"])


@pytest.mark.parametrize(
    ("kind", "indices"),
    [
        *SEVERAL,
        pytest.param("cash_transactions", (0, 6), id="cash-split"),
        pytest.param("cash_transactions", (5, 6), id="cash-same_split"),
    ],
)
@pytest.mark.usefixtures("_more_transactions")
def test_save_several_without_change(
    editor: Editor, kind: str, indices: tuple[int, ...]
) -> None:
    """OK changes nothing if the user changed nothing."""

    expected = _serialize(editor.record_keeper)

    editor.open(kind, indices)
    editor.click_ok()

    assert editor.errors == []
    assert _serialize(editor.record_keeper) == expected


@pytest.mark.parametrize("kind", PRESENTERS)
@pytest.mark.usefixtures("_more_transactions")
def test_save_one_without_change(editor: Editor, kind: str) -> None:
    """OK changes nothing if the user changed nothing. A refunded transaction can be
    only viewed."""

    expected = _serialize(editor.record_keeper)

    for index, transaction in enumerate(getattr(editor.record_keeper, kind)):
        editor.errors.clear()
        editor.open(kind, (index,))
        if transaction.description == "refunded":
            [error] = editor.errors
            assert "have been refunded" in str(error)
        else:
            assert editor.errors == []
            editor.click_ok()
            assert editor.errors == []
        assert _serialize(editor.record_keeper) == expected


@pytest.mark.parametrize("kind", [kind for kind in PRESENTERS if "refund" not in kind])
def test_all_edit_modes_are_tested(editor: Editor, kind: str) -> None:
    """If an EditMode is added, SEVERAL needs a selection which leads to it."""

    several: list[Any] = [param.values for param in SEVERAL]
    selections = [(0,)] + [indices for kind_, indices in several if kind_ == kind]
    dialogs = [editor.open(kind, indices) for indices in selections]
    name = "edit_mode" if "security" in kind else "_edit_mode"
    modes = {getattr(dialog, name) for dialog in dialogs}

    edit_mode = type(getattr(dialogs[0], name))
    assert modes == set(edit_mode) - {edit_mode.ADD}


@pytest.mark.parametrize("kind", [kind for kind in PRESENTERS if "refund" not in kind])
@pytest.mark.usefixtures("_more_transactions")
def test_duplicate_without_change(editor: Editor, kind: str) -> None:
    """The dialog copies all fields."""

    def serialize(transaction: Transaction) -> dict[str, Any]:
        ignored = ("uuid", "datetime_created")
        data = transaction.serialize().items()
        return {key: value for key, value in data if key not in ignored}

    record_keeper = editor.record_keeper
    for transaction in getattr(record_keeper, kind):
        uuids = set(record_keeper.transaction_uuid_dict)

        editor.duplicate(kind, transaction)
        editor.click_ok()

        assert editor.errors == []
        [uuid] = set(record_keeper.transaction_uuid_dict) - uuids
        duplicate = record_keeper.transaction_uuid_dict[uuid]
        assert serialize(duplicate) == serialize(transaction)


@pytest.mark.parametrize(
    ("kind", "arguments"),
    [
        ("cash_transactions", (CashTransactionType.EXPENSE, ())),
        ("cash_transfers", ((),)),
        ("security_transactions", (SecurityTransactionType.BUY,)),
        ("security_transfers", ((),)),
    ],
)
def test_add_without_change(
    editor: Editor, kind: str, arguments: tuple[Any, ...]
) -> None:
    """An empty transaction is refused with a message."""

    expected = _serialize(editor.record_keeper)

    editor.add(kind, *arguments)
    editor.click_ok()

    assert len(editor.errors) == 1
    assert _serialize(editor.record_keeper) == expected


@pytest.mark.usefixtures("_more_transactions")
def test_add_refund_without_change(editor: Editor) -> None:
    """The whole remaining amount is refunded by default."""

    refunded = editor.record_keeper.cash_transactions[4]
    assert refunded.description == "refunded"

    editor.add("refund_transactions", (refunded,))
    editor.click_ok()

    assert editor.errors == []
    refund = editor.record_keeper.refund_transactions[-1]
    amounts = [amount.value_rounded for _, amount in refund.category_amount_pairs]
    assert amounts == [Decimal("48.90"), 0, 0]
    amounts = [amount.value_rounded for _, amount in refund.tag_amount_pairs]
    assert amounts == [Decimal("48.90"), Decimal("6.00")]


@pytest.mark.parametrize("kind", ["security_transactions", "security_transfers"])
def test_save_equal_shares_of_two_securities(editor: Editor, kind: str) -> None:
    """The number of shares is not rounded."""

    record_keeper = editor.record_keeper
    for security in ("One", "Two"):
        if kind == "security_transactions":
            buy = SecurityTransactionType.BUY
            record_keeper.add_security_transaction(
                "", DATETIME, buy, security, "1.25", 1, "X", "A"
            )
        else:
            record_keeper.add_security_transfer(
                "", DATETIME, security, "1.25", "X", "Y"
            )
    expected = _serialize(record_keeper)

    editor.open(kind, (-2, -1))
    editor.click_ok()

    assert editor.errors == []
    assert _serialize(record_keeper) == expected


@pytest.mark.parametrize("kind", ["security_transactions", "security_transfers"])
def test_edit_shares_of_two_securities(editor: Editor, kind: str) -> None:
    """A security with many decimals must not affect the others, as the number in the
    box is not exact then. Selecting a security only for a moment changes nothing."""

    record_keeper = editor.record_keeper
    record_keeper.add_security("Coin", "COIN", "Crypto", "CZK", 18)
    for security in ("One", "Two"):
        if kind == "security_transactions":
            buy = SecurityTransactionType.BUY
            record_keeper.add_security_transaction(
                "", DATETIME, buy, security, "1.1", 1, "X", "A"
            )
        else:
            record_keeper.add_security_transfer("", DATETIME, security, "1.1", "X", "Y")
    expected = _serialize(record_keeper)

    dialog = editor.open(kind, (-2, -1))
    dialog.security_name = "One"
    dialog.securityComboBox.setCurrentText("")
    editor.click_ok()

    assert editor.errors == []
    assert _serialize(record_keeper) == expected


def test_save_cash_transfers_with_equal_numbers(editor: Editor) -> None:
    """Numbers are equal, but currencies are not."""

    record_keeper = editor.record_keeper
    for sender, recipient in (("A", "E"), ("E", "A")):
        record_keeper.add_cash_transfer("", DATETIME, sender, recipient, 70, 70)
    expected = _serialize(record_keeper)

    editor.open("cash_transfers", (-2, -1))
    editor.click_ok()

    assert editor.errors == []
    assert _serialize(record_keeper) == expected


@pytest.mark.parametrize(
    ("accounts", "amounts", "tags"),
    [
        pytest.param(("A", "E"), (70, 70), [], id="currencies"),
        pytest.param(("A", "A"), (70, 80), [("Tag", Decimal(50))], id="tag_amounts"),
    ],
)
def test_save_cash_transactions_with_equal_numbers(
    editor: Editor,
    accounts: tuple[str, str],
    amounts: tuple[int, int],
    tags: list[tuple[str, Decimal]],
) -> None:
    """Numbers are equal, but currencies or totals are not."""

    record_keeper = editor.record_keeper
    for account, amount in zip(accounts, amounts, strict=True):
        record_keeper.add_cash_transaction(
            "",
            DATETIME,
            CashTransactionType.EXPENSE,
            account,
            "Shop",
            [("Food", Decimal(amount))],
            tags,
        )
    expected = _serialize(record_keeper)

    editor.open("cash_transactions", (-2, -1))
    editor.click_ok()

    assert editor.errors == []
    assert _serialize(record_keeper) == expected


def test_save_refund_with_many_decimals(editor: Editor) -> None:
    """The amount is not rounded to two decimals."""

    record_keeper = editor.record_keeper
    record_keeper.add_currency("BTC", 8)
    record_keeper.add_cash_account("Coins", "BTC", 1, "")
    pairs = [("Food", Decimal("0.12345678"))]
    record_keeper.add_cash_transaction(
        "", DATETIME, CashTransactionType.EXPENSE, "Coins", "Shop", pairs, []
    )
    refunded = record_keeper.cash_transactions[-1]
    date = DATETIME + timedelta(days=1)
    record_keeper.add_refund("", date, refunded.uuid, "Coins", "Shop", pairs, [])
    expected = _serialize(record_keeper)

    editor.open("refund_transactions", (-1,))
    editor.click_ok()

    assert editor.errors == []
    assert _serialize(record_keeper) == expected


def test_save_price_with_many_decimals(editor: Editor) -> None:
    """The price keeps its decimals, although the settings now allow fewer of them."""

    record_keeper = editor.record_keeper
    price = Decimal("0.123456789")
    buy = SecurityTransactionType.BUY
    record_keeper.add_security_transaction("", DATETIME, buy, "One", 1, price, "X", "A")
    expected = _serialize(record_keeper)

    editor.open("security_transactions", (-1,))
    editor.click_ok()

    assert editor.errors == []
    assert _serialize(record_keeper) == expected


def test_refund_in_currency_without_decimals(editor: Editor) -> None:
    """Amounts which do not exist in the currency cannot be entered."""

    record_keeper = editor.record_keeper
    record_keeper.add_cash_transaction(
        "",
        DATETIME,
        CashTransactionType.EXPENSE,
        "J",
        "Shop",
        [("Food", Decimal(1234))],
        [("Tag", Decimal(1000))],
    )

    dialog = editor.add("refund_transactions", (record_keeper.cash_transactions[-1],))

    boxes = dialog.findChildren(QDoubleSpinBox)
    assert len(boxes) == 3
    assert [box.decimals() for box in boxes] == [0, 0, 0]


@pytest.mark.parametrize("name", ["World ETF [Acc]", "[Acc] World", "World"])
@pytest.mark.parametrize("kind", ["security_transactions", "security_transfers"])
def test_brackets_in_security_name(editor: Editor, kind: str, name: str) -> None:
    """The dialogs show the symbol in brackets after the name, so brackets in the name
    must not be mistaken for it."""

    record_keeper = editor.record_keeper
    record_keeper.add_security(name, "WRLD", "ETF", "CZK", 2)
    record_keeper.add_security("World [NEW]", "", "ETF", "CZK", 2)
    buy = SecurityTransactionType.BUY
    record_keeper.add_security_transaction("", DATETIME, buy, name, 5, 1, "X", "A")
    record_keeper.add_security_transfer("", DATETIME, name, 1, "X", "Y")
    expected = _serialize(record_keeper)

    dialog = editor.open(kind, (-1,))
    assert dialog.securityComboBox.currentText() == f"{name} [WRLD]"
    assert dialog.security_name == name
    assert dialog.sharesDoubleSpinBox.isEnabled()
    editor.click_ok()

    assert editor.errors == []
    assert _serialize(record_keeper) == expected
    for text, result in (
        (name, name),  # typed without the symbol
        ("World [NEW]", "World [NEW]"),
        ("Other", "Other"),  # the message about it needs the name
        ("", None),
    ):
        dialog.securityComboBox.setCurrentText(text)
        assert dialog.security_name == result


@pytest.fixture
def _precise_items(record_keeper: RecordKeeper) -> None:
    """Accounts and a security with so many decimals that boxes show inexact numbers."""

    record_keeper.add_currency("ETH", 18)
    for name in ("P", "Q", "R"):
        record_keeper.add_cash_account(name, "ETH", 10, "")
    record_keeper.add_security("Coin", "COIN", "Crypto", "CZK", 18)


@pytest.mark.usefixtures("_precise_items")
def test_save_inexact_numbers(editor: Editor) -> None:
    """A box stores a binary number, which is for example 1.100000000000000089. The
    digits which nobody entered are not saved."""

    record_keeper = editor.record_keeper
    amount = Decimal("1.1")
    buy = SecurityTransactionType.BUY
    record_keeper.add_security_transaction(
        "", DATETIME, buy, "Coin", amount, 1, "X", "A"
    )
    record_keeper.add_security_transfer("", DATETIME, "Coin", amount, "X", "Y")
    record_keeper.add_cash_transfer("", DATETIME, "P", "Q", amount, amount)
    record_keeper.add_cash_transaction(
        "",
        DATETIME,
        CashTransactionType.EXPENSE,
        "P",
        "Shop",
        [("Food", amount)],
        [("Tag", Decimal("0.3"))],
    )
    expected = _serialize(record_keeper)

    for kind in PRESENTERS:
        if "refund" in kind:
            continue
        editor.open(kind, (-1,))
        editor.click_ok()
        assert editor.errors == []

    assert _serialize(record_keeper) == expected


@pytest.mark.usefixtures("_precise_items")
@pytest.mark.parametrize(
    ("accounts", "decimals"),
    [
        (("AB", "BA"), (2, 2)),
        (("PQ", "QR"), (18, 18)),
        (("AP", "BQ"), (2, 18)),
        (("PJ", "QA"), (18, 0)),
    ],
)
def test_decimals_of_transfers_with_different_accounts(
    editor: Editor, accounts: tuple[str, str], decimals: tuple[int, int]
) -> None:
    """The boxes fit the edited accounts, not all accounts of the file. Swapping empty
    accounts swaps the decimals with the amounts."""

    record_keeper = editor.record_keeper
    for sender, recipient in accounts:
        record_keeper.add_cash_transfer("", DATETIME, sender, recipient, 1, 2)
    expected = _serialize(record_keeper)

    dialog = editor.open("cash_transfers", (-2, -1))
    boxes = (dialog.sentDoubleSpinBox, dialog.receivedDoubleSpinBox)
    assert tuple(box.decimals() for box in boxes) == decimals
    dialog._swap_accounts()
    assert tuple(box.decimals() for box in boxes) == decimals[::-1]
    dialog._swap_accounts()
    editor.click_ok()

    assert editor.errors == []
    assert _serialize(record_keeper) == expected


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


@pytest.mark.parametrize("kind", ["security_transactions", "security_transfers"])
def test_available_shares_before_the_original_date(editor: Editor, kind: str) -> None:
    """The edited shares were not gone yet on an earlier day, so they are added to
    the available shares only on their original date and later."""

    record_keeper = editor.record_keeper
    if kind == "security_transactions":
        record_keeper.add_security_transaction(
            "sale",
            DATETIME + timedelta(days=50),
            SecurityTransactionType.SELL,
            "Three",
            4,
            5,
            "X",
            "E",
        )
    else:
        record_keeper.add_security_transfer(
            "transfer", DATETIME + timedelta(days=50), "Three", 4, "X", "Y"
        )
    dialog = editor.open(kind, [-1])
    assert dialog.sharesDoubleSpinBox.suffix() == " / 10.00"
    for days in (49, 51, 50):
        dialog.datetime_ = DATETIME + timedelta(days=days)
        assert dialog.sharesDoubleSpinBox.suffix() == " / 10.00"


def test_available_shares_of_duplicated_sale(editor: Editor) -> None:
    """The available shares are shown as soon as the dialog opens."""

    record_keeper = editor.record_keeper
    record_keeper.add_security_transaction(
        "sale",
        DATETIME + timedelta(days=50),
        SecurityTransactionType.SELL,
        "Three",
        4,
        5,
        "X",
        "E",
    )

    editor.duplicate("security_transactions", record_keeper.security_transactions[-1])

    dialog = editor._presenter._dialog
    assert dialog.sharesDoubleSpinBox.suffix() == " / 6.00"


@pytest.mark.parametrize(
    ("kind", "arguments"),
    [
        ("security_transactions", (SecurityTransactionType.BUY,)),
        ("security_transfers", ([],)),
    ],
)
def test_message_if_security_is_missing(
    editor: Editor, kind: str, arguments: tuple[Any, ...]
) -> None:
    """The message says what to do instead of describing an internal error."""

    dialog = editor.add(kind, *arguments)
    if kind == "security_transactions":
        dialog.cash_account_path = "A"
        dialog.security_account_path = "X"

    editor.click_ok()

    assert editor.errors == ["Select a Security first."]


@pytest.mark.parametrize("is_type_changed", [False, True])
def test_log_of_type_change(
    editor: Editor, caplog: pytest.LogCaptureFixture, *, is_type_changed: bool
) -> None:
    """The log contains the type of a cash transaction only if it was changed."""

    editor.record_keeper.add_category("Both", CategoryType.DUAL_PURPOSE)
    editor.record_keeper.edit_cash_transactions(
        [editor.record_keeper.cash_transactions[0].uuid],
        category_path_amount_pairs=[("Both", Decimal(1))],
    )
    caplog.set_level("INFO")
    dialog = editor.open("cash_transactions", [0])
    if is_type_changed:
        dialog.incomeRadioButton.setChecked(True)
        dialog.category_amount_pairs = [("Both", Decimal(1))]

    editor.click_ok()

    assert editor.errors == []
    assert ("type='INCOME'" in caplog.text) == is_type_changed
    assert ("type='EXPENSE'" in caplog.text) is False
