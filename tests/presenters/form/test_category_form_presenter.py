"""Moving of categories in the tree."""

from unittest.mock import Mock

import pytest
from PyQt6.QtCore import QModelIndex, Qt
from src.models.model_objects.attributes import CategoryType
from src.models.record_keeper import RecordKeeper
from src.presenters.form import category_form_presenter
from src.presenters.form.category_form_presenter import CategoryFormPresenter
from src.views.dialogs.category_dialog import CategoryDialog
from src.views.forms.category_form import CategoryForm
lazy from pytestqt.qtbot import QtBot


@pytest.mark.parametrize("position", [1, 2, 3, 4])
def test_position_of_edited_category(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch, position: int
) -> None:
    """The tree shows the categories in the right order. The dialog does not allow
    a position higher than the number of categories, but it would be handled too."""

    record_keeper = RecordKeeper()
    for name in ("A", "B", "C"):
        record_keeper.add_category(name, CategoryType.INCOME)
    form = CategoryForm(None)
    qtbot.add_widget(form)
    presenter = CategoryFormPresenter(form, record_keeper, Mock())
    presenter.load_record_keeper(record_keeper)
    presenter.show_form()
    model = presenter._get_current_model()
    proxy = presenter._proxy_income
    errors: list[Exception] = []
    monkeypatch.setattr(category_form_presenter, "handle_exception", errors.append)

    def edit(dialog: CategoryDialog) -> None:
        dialog.maximum_position = 4
        dialog.position = position
        dialog.signal_ok.emit()

    monkeypatch.setattr(CategoryDialog, "exec", edit)
    (index,) = proxy.match(proxy.index(0, 0), Qt.ItemDataRole.DisplayRole, "C")
    form.get_current_tree_view().setCurrentIndex(index)
    presenter._run_dialog(edit=True)

    expected = ["A", "B"]
    expected.insert(position - 1, "C")
    root = QModelIndex()
    names = [model.index(row, 0, root).data() for row in range(3)]
    assert names == expected
    root_categories = record_keeper.root_income_categories
    assert [category.name for category in root_categories] == expected
    assert not errors
