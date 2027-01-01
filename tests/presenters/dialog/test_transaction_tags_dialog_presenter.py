from datetime import datetime
from decimal import Decimal

import pytest
from PyQt6.QtWidgets import QWidget
from src.models.model_objects.cash_objects import CashTransactionType
from src.models.record_keeper import RecordKeeper
from src.models.user_settings import user_settings
from src.presenters.dialog import transaction_tags_dialog_presenter
from src.presenters.dialog.transaction_tags_dialog_presenter import (
    TransactionTagsDialogPresenter,
)
from src.presenters.utilities import check_for_nonexistent_attributes
from src.views.dialogs.transaction_tags_dialog import TransactionTagsDialog
lazy from pytestqt.qtbot import QtBot


@pytest.mark.parametrize("names", [["Unknown"], ["Tag", "Unknown"], ["Tag"]])
def test_remove_tags(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch, names: list[str]
) -> None:
    """A tag which does not exist is not created only to be removed. The user is told
    about it, and no tag is removed."""

    record_keeper = RecordKeeper()
    record_keeper.add_currency("CZK", 2)
    record_keeper.add_cash_account("Cash", "CZK", 0, "")
    record_keeper.add_cash_transaction(
        "",
        datetime.now(user_settings.settings.time_zone),
        CashTransactionType.EXPENSE,
        "Cash",
        "Shop",
        [("Food", Decimal(1))],
        [("Tag", Decimal(1))],
    )
    messages: list[str] = []
    questions: list[str] = []
    monkeypatch.setattr(
        transaction_tags_dialog_presenter,
        "display_error_message",
        lambda text, **_: messages.append(text),
        raising=False,
    )

    def answer_yes(_: QWidget, text: str, **__: str) -> bool:
        questions.append(text)
        return True

    monkeypatch.setattr(
        check_for_nonexistent_attributes, "ask_yes_no_question", answer_yes
    )
    monkeypatch.setattr(TransactionTagsDialog, "tags", names)
    monkeypatch.setattr(
        TransactionTagsDialog, "exec", lambda dialog: dialog.signal_ok.emit()
    )
    parent = QWidget()
    qtbot.add_widget(parent)
    presenter = TransactionTagsDialogPresenter(parent, record_keeper)

    presenter.run_remove_dialog(record_keeper.transactions)

    assert questions == []
    assert [tag.name for tag in record_keeper.tags] == ["Tag"]
    tags = record_keeper.transactions[0].tags
    if "Unknown" in names:
        (message,) = messages
        assert "Unknown" in message
        assert len(tags) == 1
    else:
        assert messages == []
        assert len(tags) == 0
