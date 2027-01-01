from PyQt6.QtWidgets import QWidget
from src.models.transaction_filters.type_filter import TYPE_NAME_DICT
from src.presenters.form.transaction_filter.type_filter_presenter import (
    TypeFilterPresenter,
)
from src.views.forms.transaction_filter_form import TransactionFilterForm
lazy from pytestqt.qtbot import QtBot


def test_all_types_are_checked_at_first(qtbot: QtBot) -> None:
    """The presenter starts with all types checked, before any filter is loaded."""

    parent = QWidget()
    qtbot.add_widget(parent)
    presenter = TypeFilterPresenter(TransactionFilterForm(parent, "CZK"))
    assert presenter.checked_types == frozenset(TYPE_NAME_DICT)
