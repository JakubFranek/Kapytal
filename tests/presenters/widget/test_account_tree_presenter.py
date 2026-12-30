from unittest.mock import Mock
lazy from collections.abc import Callable

import pytest
from PyQt6.QtCore import QModelIndex, Qt
from src.models.record_keeper import RecordKeeper
from src.presenters.main_presenter import MainPresenter
from src.views.base_classes.custom_dialog import CustomDialog
from src.views.main_view import MainView
lazy from PyQt6.QtCore import QAbstractItemModel
lazy from pytestqt.qtbot import QtBot
lazy from src.presenters.widget.account_tree_presenter import AccountTreePresenter


@pytest.fixture
def presenter(qtbot: QtBot, monkeypatch: pytest.MonkeyPatch) -> MainPresenter:
    """Only one account is unchecked, so the account filter is used."""

    monkeypatch.setattr(CustomDialog, "exec", lambda _: None, raising=False)
    rk = RecordKeeper()
    rk.add_currency("CZK", 2)
    rk.add_account_group("Group")
    for name in ("Unchecked", "First", "Second", "Third"):
        rk.add_cash_account(f"Group/{name}", "CZK", 0, "")
    rk.add_security_account("Broker")

    view = MainView()
    qtbot.add_widget(view)
    presenter = MainPresenter(view, Mock())
    view.show()
    presenter.show_welcome_dialog()
    presenter._load_record_keeper(rk)
    view.set_close_allowed(allowed=True)  # no question about unsaved changes

    tree_presenter = presenter._account_tree_presenter
    tree_presenter._view.treeView.expandAll()
    _select(tree_presenter, "Group/Unchecked")
    tree_presenter._model.set_selected_check_state(checked=False, only=False)
    tree_presenter._check_state_changed()
    return presenter


def _select(presenter: AccountTreePresenter, path: str) -> None:
    items = {item.path: item for item in presenter._record_keeper.account_items}
    index = presenter._model.get_index_from_item(items[path])
    presenter._view.treeView.setCurrentIndex(presenter._proxy.mapFromSource(index))


def _get_paths(
    model: QAbstractItemModel, parent: QModelIndex | None = None, path: str = ""
) -> list[str]:
    """Reads the whole tree in the same way as the view when it is painted."""

    parent = parent or QModelIndex()
    paths: list[str] = []
    for row in range(model.rowCount(parent)):
        index = model.index(row, 0, parent)
        if not index.isValid():
            paths.append(f"{path}<invalid row {row}>")
            continue
        item_path = path + str(model.data(index, Qt.ItemDataRole.DisplayRole))
        paths.append(item_path)
        paths.extend(_get_paths(model, index, item_path + "/"))
    return paths


def _remove(presenter: AccountTreePresenter) -> None:
    _select(presenter, "Group/Second")
    presenter.remove_item()


def _add_cash_account(presenter: AccountTreePresenter) -> None:
    dialog_presenter = presenter._cash_account_dialog_presenter
    _select(presenter, "Group")
    dialog_presenter.run_add_dialog()
    dialog_presenter._dialog.path = "Group/New"
    dialog_presenter.add_cash_account()


def _add_security_account(presenter: AccountTreePresenter) -> None:
    dialog_presenter = presenter._security_account_dialog_presenter
    _select(presenter, "Group")
    dialog_presenter.run_add_dialog()
    dialog_presenter._dialog.path = "Group/New"
    dialog_presenter.add_security_account()


def _add_account_group(presenter: AccountTreePresenter) -> None:
    dialog_presenter = presenter._account_group_dialog_presenter
    _select(presenter, "Group")
    dialog_presenter.run_add_dialog()
    dialog_presenter._dialog.path = "Group/New"
    dialog_presenter.add_account_group()


def _move_cash_account(presenter: AccountTreePresenter) -> None:
    dialog_presenter = presenter._cash_account_dialog_presenter
    _select(presenter, "Group/Third")
    dialog_presenter.run_edit_dialog()
    dialog_presenter._dialog.path = "Third"
    dialog_presenter.edit_cash_account()


def _move_security_account(presenter: AccountTreePresenter) -> None:
    dialog_presenter = presenter._security_account_dialog_presenter
    _select(presenter, "Broker")
    dialog_presenter.run_edit_dialog()
    dialog_presenter._dialog.path = "Group/Broker"
    dialog_presenter.edit_security_account()


def _rename_account_group(presenter: AccountTreePresenter) -> None:
    dialog_presenter = presenter._account_group_dialog_presenter
    _select(presenter, "Group")
    dialog_presenter.run_edit_dialog()
    dialog_presenter._dialog.path = "Renamed"
    dialog_presenter.edit_account_group()


@pytest.mark.parametrize(
    "change",
    [
        _remove,
        _add_cash_account,
        _add_security_account,
        _add_account_group,
        _move_cash_account,
        _move_security_account,
        _rename_account_group,
    ],
)
def test_tree_is_complete_when_others_are_notified(
    presenter: MainPresenter, change: Callable[[AccountTreePresenter], None]
) -> None:
    """The change of checked accounts opens a busy dialog, so the tree can be painted
    at that time. The view must already know about the added or removed row."""

    tree_presenter = presenter._account_tree_presenter
    seen: list[list[str]] = []
    checked: list[set[str]] = []

    def read_tree() -> None:
        seen.append(sorted(_get_paths(tree_presenter._proxy)))
        checked.append({item.path for item in tree_presenter.checked_accounts})

    tree_presenter.event_check_state_changed.insert(0, read_tree)

    change(tree_presenter)

    record_keeper = presenter._record_keeper
    expected = sorted(item.path for item in record_keeper.account_items)
    assert sorted(_get_paths(tree_presenter._proxy)) == expected
    assert seen
    assert seen == [expected] * len(seen)

    # everything except for the unchecked account is displayed
    all_paths = {account.path for account in record_keeper.accounts}
    unchecked = {path for path in all_paths if path.endswith("/Unchecked")}
    assert checked[-1] == all_paths - unchecked
    shown = presenter._transactions_presenter._account_tree_shown_accounts
    assert {account.path for account in shown} == all_paths - unchecked


def test_expanded_items_after_search(presenter: MainPresenter) -> None:
    """A search expands the whole tree. When it is cleared, the tree looks as before."""

    presenter._record_keeper.add_account_group("Group/Inner")
    presenter._record_keeper.add_cash_account("Group/Inner/Deep", "CZK", 0, "")
    presenter._load_record_keeper(presenter._record_keeper)
    tree_presenter = presenter._account_tree_presenter
    tree, proxy = tree_presenter._view.treeView, tree_presenter._proxy
    search = tree_presenter._view.searchLineEdit

    def get_expanded() -> list[str]:
        groups = presenter._record_keeper.account_groups
        indexes = {
            group.path: proxy.mapFromSource(
                tree_presenter._model.get_index_from_item(group)
            )
            for group in groups
        }
        return [path for path, index in indexes.items() if tree.isExpanded(index)]

    for expanded in ([], ["Group"], ["Group", "Group/Inner"]):
        tree.collapseAll()
        for path in expanded:
            group = presenter._record_keeper.get_account_group(path)
            index = tree_presenter._model.get_index_from_item(group)
            tree.expand(proxy.mapFromSource(index))
        search.setText("d")
        search.setText("deep")
        assert get_expanded() == ["Group", "Group/Inner"]
        search.setText("")
        assert get_expanded() == expanded


def test_search_after_the_file_changed(presenter: MainPresenter) -> None:
    """Groups which were deleted during the search are ignored."""

    presenter._record_keeper.add_account_group("Other")
    presenter._load_record_keeper(presenter._record_keeper)
    tree_presenter = presenter._account_tree_presenter
    tree_presenter._view.treeView.expandAll()
    search = tree_presenter._view.searchLineEdit
    search.setText("o")
    _select(tree_presenter, "Other")
    tree_presenter.remove_item()
    search.setText("")
    assert "Other" not in _get_paths(tree_presenter._proxy)
