from unittest.mock import Mock

import pytest
from src.views.widgets import multiple_tags_selector_widget
from src.views.widgets.multiple_tags_selector_widget import MultipleTagsSelectorWidget
lazy from PyQt6.QtWidgets import QWidget
lazy from pytestqt.qtbot import QtBot


@pytest.fixture
def widget(parent_widget: QWidget) -> MultipleTagsSelectorWidget:
    tag_names = ("Food", "Car insurance", "Trip")
    widget = MultipleTagsSelectorWidget(parent_widget, tag_names)
    parent_widget.show()
    widget.line_edit.setFocus()
    return widget


@pytest.mark.parametrize(
    ("typed", "expected"),
    [
        ("Car", ("Car insurance",)),
        ("Car ", ("Car insurance",)),
        (" car", ("Car insurance",)),
        ("Food;Car", ("Food", "Car insurance")),
        ("Food; Car ", ("Food", "Car insurance")),
        ("Food; ;Car ", ("Food", "Car insurance")),
    ],
)
def test_completion_replaces_the_typed_text(
    widget: MultipleTagsSelectorWidget,
    qtbot: QtBot,
    typed: str,
    expected: tuple[str, ...],
) -> None:
    """The chosen tag replaces everything typed after the last semicolon."""

    qtbot.keyClicks(widget.line_edit, typed)
    widget._tags_completer.activated.emit("Car insurance")

    assert widget.line_edit.text() == "; ".join(expected)
    assert widget.tag_names == expected


@pytest.mark.parametrize("text", ["Food; ", "Food;", " ; Food", "Food;;"])
def test_empty_names_are_ignored(widget: MultipleTagsSelectorWidget, text: str) -> None:
    """A semicolon without a name does not add an empty tag, which would be refused."""

    widget.line_edit.setText(text)

    assert widget.tag_names == ("Food",)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("", ("Trip",)),
        (" ", ("Trip",)),
        ("Food; ", ("Food", "Trip")),
        ("Trip", ("Trip",)),
    ],
)
def test_select_tag_from_list(
    widget: MultipleTagsSelectorWidget,
    monkeypatch: pytest.MonkeyPatch,
    text: str,
    expected: tuple[str, ...],
) -> None:
    """A selected tag is added once."""

    module = multiple_tags_selector_widget
    monkeypatch.setattr(module, "ask_user_for_selection", Mock(return_value="Trip"))
    widget.line_edit.setText(text)

    widget.actionSelect_Tag.trigger()

    assert widget.tag_names == expected
