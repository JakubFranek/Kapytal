from typing import Any
from unittest.mock import Mock

import pytest
from src.models.record_keeper import RecordKeeper
from src.presenters.form import tag_form_presenter
from src.presenters.form.tag_form_presenter import TagFormPresenter
from src.views.forms.tag_form import TagForm
lazy from pytestqt.qtbot import QtBot


@pytest.fixture
def dialog() -> Mock:
    return Mock(name="TagDialog")


@pytest.fixture
def data_changed() -> Mock:
    return Mock()


@pytest.fixture
def presenter(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch, dialog: Mock, data_changed: Mock
) -> TagFormPresenter:
    """A presenter in the middle of renaming tag "A" to "B", which exists."""

    record_keeper = RecordKeeper()
    record_keeper.add_tag("A")
    record_keeper.add_tag("B")
    view = TagForm(None)
    qtbot.add_widget(view)
    presenter = TagFormPresenter(view, record_keeper, Mock())
    dialog.name = "B"
    monkeypatch.setattr(presenter, "_dialog", dialog, raising=False)
    monkeypatch.setattr(presenter, "event_data_changed", data_changed)
    view.tableView.selectRow(0)
    assert [tag.name for tag in presenter._model.get_selected_attributes()] == ["A"]
    return presenter


@pytest.mark.parametrize("accept", [True, False])
def test_merge(
    presenter: TagFormPresenter,
    dialog: Mock,
    data_changed: Mock,
    monkeypatch: pytest.MonkeyPatch,
    *,
    accept: bool,
) -> None:
    """Renaming to an existing name merges the tags only if the user agrees."""

    monkeypatch.setattr(tag_form_presenter, "ask_yes_no_question", lambda *_: accept)

    presenter._rename_tag()

    names = [tag.name for tag in presenter._record_keeper.tags]
    assert names == (["B"] if accept else ["A", "B"])
    assert presenter._model.rowCount() == len(names)
    assert dialog.close.called == accept
    assert data_changed.called == accept


def test_failed_merge_shows_error(
    presenter: TagFormPresenter,
    dialog: Mock,
    data_changed: Mock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An exception leaving the presenter would quit the app."""

    edit_attribute = RecordKeeper.edit_attribute
    error = ValueError("Merge failed")

    def fail_to_merge(*args: Any, merge: bool = False) -> None:
        if merge:
            raise error
        edit_attribute(*args)

    handle_exception = Mock()
    monkeypatch.setattr(RecordKeeper, "edit_attribute", fail_to_merge)
    monkeypatch.setattr(tag_form_presenter, "ask_yes_no_question", lambda *_: True)
    monkeypatch.setattr(tag_form_presenter, "handle_exception", handle_exception)

    presenter._rename_tag()

    handle_exception.assert_called_once_with(error)
    assert presenter._model.rowCount() == 2
    assert not dialog.close.called
    assert not data_changed.called
