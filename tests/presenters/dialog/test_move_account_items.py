from typing import Any
from unittest.mock import Mock

import pytest
from PyQt6.QtTest import QAbstractItemModelTester
from PyQt6.QtWidgets import QWidget
from src.models.record_keeper import RecordKeeper
from src.presenters.dialog import (
    account_group_dialog_presenter,
    cash_account_dialog_presenter,
    security_account_dialog_presenter,
)
from src.presenters.widget.account_tree_presenter import AccountTreePresenter
from src.view_models.account_tree_model import AccountTreeModel
from src.views.base_classes.custom_dialog import CustomDialog
from src.views.constants import AccountTreeColumn
from src.views.widgets.account_tree_widget import AccountTreeWidget
from tests.view_models.get_rows import get_rows
lazy from pytestqt.qtbot import QtBot
lazy from src.models.base_classes.account import Account
lazy from src.models.model_objects.account_group import AccountGroup

ITEMS = {
    "A": "account_group",
    "A/B": "account_group",
    "A/B/E": "account_group",
    "A/C": "account_group",
    "A/wallet": "cash_account",
    "D": "account_group",
    "cash": "cash_account",
    "shares": "security_account",
}


class Editor:
    """A new account tree, with the dialog opened for the item at the path."""

    def __init__(self, qtbot: QtBot, monkeypatch: Any, path: str) -> None:
        self.errors: list[Exception] = []
        monkeypatch.setattr(CustomDialog, "exec", lambda _: None, raising=False)
        for module in (
            account_group_dialog_presenter,
            cash_account_dialog_presenter,
            security_account_dialog_presenter,
        ):
            monkeypatch.setattr(module, "handle_exception", self.errors.append)

        self.record_keeper = RecordKeeper()
        self.record_keeper.add_currency("CZK", 2)
        for item_path, kind in ITEMS.items():
            if kind == "account_group":
                self.record_keeper.add_account_group(item_path)
            elif kind == "cash_account":
                self.record_keeper.add_cash_account(item_path, "CZK", 0, "")
            else:
                self.record_keeper.add_security_account(item_path)
        items = {item.path: item for item in self.record_keeper.account_items}
        self.item = items[path]

        self._parent = QWidget()
        qtbot.add_widget(self._parent)
        view = AccountTreeWidget(self._parent)
        self._presenter = AccountTreePresenter(view, self.record_keeper)
        self._presenter.load_record_keeper(self.record_keeper)
        self.model = self._presenter._model
        self._tester = QAbstractItemModelTester(
            self.model, QAbstractItemModelTester.FailureReportingMode.Fatal
        )
        index = self.model.get_index_from_item(self.item)
        view.treeView.setCurrentIndex(self._presenter._proxy.mapFromSource(index))
        self._presenter._edit_item()
        name = f"_{ITEMS[path]}_dialog_presenter"
        self.dialog = getattr(self._presenter, name)._dialog

    @property
    def paths(self) -> list[str]:
        return [item.path for item in self.record_keeper.account_items]

    def get_siblings(self, group_path: str) -> list[Account | AccountGroup]:
        if not group_path:
            return list(self.record_keeper.root_account_items)
        return list(self.record_keeper.get_account_group(group_path).children)


@pytest.mark.parametrize("path", ITEMS)
def test_save_without_change(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch, path: str
) -> None:
    """OK does not move the item if the user changed nothing."""

    editor = Editor(qtbot, monkeypatch, path)
    paths = editor.paths
    assert editor.dialog.path == path

    editor.dialog.signal_ok.emit()

    assert editor.errors == []
    assert editor.paths == paths


@pytest.mark.parametrize("path", ITEMS)
def test_move_everywhere(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch, path: str
) -> None:
    """Every item can be moved to every position of every group, except below itself.
    Qt checks the tree meanwhile, and it must look the same as a newly loaded one."""

    name = path.rpartition("/")[2]
    groups = ["", *(item for item, kind in ITEMS.items() if kind == "account_group")]
    for group in groups:
        new_path = f"{group}/{name}".lstrip("/")
        position = 0
        while True:
            position += 1
            editor = Editor(qtbot, monkeypatch, path)
            paths = editor.paths
            editor.dialog.path = new_path
            if position > editor.dialog.maximum_position:
                break
            editor.dialog.position = position

            editor.dialog.signal_ok.emit()

            if f"{group}/".startswith(f"{path}/"):
                assert len(editor.errors) == 1
                assert editor.paths == paths
            else:
                assert editor.errors == []
                assert editor.get_siblings(group)[position - 1] is editor.item

            new_model = AccountTreeModel(Mock(), Mock())
            new_model.load_data(editor.record_keeper.account_items, None)
            names = [row[AccountTreeColumn.NAME] for row in get_rows(editor.model)]
            assert names == [row[AccountTreeColumn.NAME] for row in get_rows(new_model)]
        assert position > 1
