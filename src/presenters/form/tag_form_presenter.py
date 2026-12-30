import logging
from contextlib import nullcontext
from typing import Any
lazy from collections.abc import Collection

from PyQt6.QtCore import QSortFilterProxyModel, Qt
from src.models.custom_exceptions import InvalidOperationError
from src.models.model_objects.attributes import AttributeType
from src.models.statistics.attribute_stats import calculate_attribute_stats
from src.presenters.utilities.event import Event
from src.presenters.utilities.handle_exception import handle_exception
from src.view_models.attribute_table_model import AttributeTableModel
from src.views.dialogs.busy_dialog import busy_indicator
from src.views.dialogs.tag_dialog import TagDialog
from src.views.utilities.message_box_functions import ask_yes_no_question
lazy from src.models.record_keeper import RecordKeeper
lazy from src.models.statistics.attribute_stats import AttributeStats
lazy from src.presenters.form.transaction_table_form_presenter import (
    TransactionTableFormPresenter,
)
lazy from src.views.forms.tag_form import TagForm

BUSY_DIALOG_TRANSACTION_LIMIT = 20_000


class TagFormPresenter:
    event_data_changed = Event()

    def __init__(
        self,
        view: TagForm,
        record_keeper: RecordKeeper,
        transaction_table_form_presenter: TransactionTableFormPresenter,
    ) -> None:
        self._view = view
        self._record_keeper = record_keeper
        self._transaction_table_form_presenter = transaction_table_form_presenter

        self._proxy = QSortFilterProxyModel(self._view.tableView)
        self._model = AttributeTableModel(self._view.tableView, self._proxy)
        self._model.load_attribute_stats(self._calculate_stats())
        self._recalculate_data = False
        self._proxy.setSourceModel(self._model)
        self._proxy.setSortRole(Qt.ItemDataRole.UserRole)
        self._proxy.setSortCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self._proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self._view.tableView.setModel(self._proxy)

        self._view.signal_add_tag.connect(lambda: self._run_tag_dialog(edit=False))
        self._view.signal_remove_tag.connect(self._remove_tag)
        self._view.signal_rename_tag.connect(lambda: self._run_tag_dialog(edit=True))
        self._view.signal_show_transactions.connect(self._show_transactions)
        self._view.signal_search_text_changed.connect(self._filter)

        self._view.finalize_setup()
        self._view.signal_selection_changed.connect(self._selection_changed)
        self._selection_changed()

    def load_record_keeper(self, record_keeper: RecordKeeper) -> None:
        self._record_keeper = record_keeper
        self._recalculate_data = True

    def data_changed(self) -> None:
        self._recalculate_data = True

    def reset_model(self) -> None:
        stats = self._try_to_calculate_stats()
        if stats is None:
            return
        self._model.pre_reset_model()
        self._model.load_attribute_stats(stats)
        self._model.post_reset_model()
        self._recalculate_data = False

    def show_form(self) -> None:
        if self._recalculate_data:
            self.reset_model()
        if not self._recalculate_data:  # still True after a failed calculation
            self._view.show_form()

    def _calculate_stats(self) -> Collection[AttributeStats]:
        relevant_transactions = (
            self._record_keeper.cash_transactions
            + self._record_keeper.refund_transactions
        )
        no_of_transactions = len(self._record_keeper.transactions)
        with (
            busy_indicator(self._view, "Calculating Tag stats, please wait...")
            if no_of_transactions >= BUSY_DIALOG_TRANSACTION_LIMIT
            else nullcontext()
        ):
            return calculate_attribute_stats(
                relevant_transactions,
                self._record_keeper.base_currency,
                self._record_keeper.tags,
            ).values()

    def _try_to_calculate_stats(self) -> Collection[AttributeStats] | None:
        """Shows a message and returns None if the stats cannot be calculated."""

        try:
            return self._calculate_stats()
        except Exception as exception:
            handle_exception(exception)
            return None

    def _calculate_stats_after_change(self) -> Collection[AttributeStats] | None:
        """Must be called after the data was changed, but before the model starts to
        add, move or remove a row, because it could not finish that without the stats.
        If they cannot be calculated, the form is closed and None is returned."""

        stats = self._try_to_calculate_stats()
        if stats is None:
            self._view.close()
            self.event_data_changed()
            self._recalculate_data = True
        return stats

    def _run_tag_dialog(self, *, edit: bool) -> None:
        self._dialog = TagDialog(self._view, edit=edit)
        if edit:
            tags = self._model.get_selected_attributes()
            if len(tags) == 0:
                raise ValueError("Cannot edit an unselected item.")
            if len(tags) > 1:
                raise ValueError("Cannot edit more than one item.")
            tag = tags[0]
            self._dialog.signal_ok.connect(self._rename_tag)
            self._dialog.name = tag.name
        else:
            self._dialog.signal_ok.connect(self._add_tag)
        logging.debug(f"Running TagDialog ({edit=})")
        self._dialog.exec()

    def _add_tag(self) -> None:
        name = self._dialog.name

        logging.info(f"Adding Tag: {name=}")
        try:
            self._record_keeper.add_tag(name)
        except Exception as exception:
            handle_exception(exception)
            return

        self._dialog.close()
        stats = self._calculate_stats_after_change()
        if stats is None:
            return
        self._model.pre_add()
        self._model.load_attribute_stats(stats)
        self._model.post_add()
        self.event_data_changed()
        self._recalculate_data = False

    def _rename_tag(self) -> None:
        tags = self._model.get_selected_attributes()
        if len(tags) == 0:
            raise ValueError("Cannot edit an unselected item.")
        if len(tags) > 1:
            raise ValueError("Cannot edit more than one item.")
        tag = tags[0]
        current_name = tag.name
        new_name = self._dialog.name

        merge = new_name != current_name and any(
            tag_.name == new_name for tag_ in self._record_keeper.tags
        )
        if merge and not ask_yes_no_question(
            self._dialog,
            f"<html>Tag <b><i>{new_name}</i></b> already exists.<br/>"
            f"Do you want to merge <b><i>{current_name}</i></b> into "
            f"<b><i>{new_name}</i></b>?</html>",
            "Merge Tags?",
        ):
            logging.debug(
                f"User cancelled Tag merge ('{current_name}' into '{new_name}')"
            )
            return

        logging.info(f"Renaming Tag '{current_name}' to '{new_name}' ({merge=})")
        try:
            self._record_keeper.edit_attribute(
                current_name, new_name, AttributeType.TAG, merge=merge
            )
        except Exception as exception:
            handle_exception(exception)
            return

        self._dialog.close()
        stats = self._calculate_stats_after_change()
        if stats is None:
            return
        if merge:
            self._model.pre_remove_item(tag)
        self._model.load_attribute_stats(stats)
        if merge:
            self._model.post_remove_item()
        else:
            self._model.item_changed(tag)
        self.event_data_changed()
        self._recalculate_data = False

    def _remove_tag(self) -> None:
        tags = self._model.get_selected_attributes()
        if len(tags) == 0:
            raise ValueError("Cannot remove an unselected item.")

        tag_names = ["'" + tag.name + "'" for tag in tags]
        logging.info(f"Removing Tags: {', '.join(tag_names)}")
        any_deleted = False
        for tag in tags:
            try:
                self._record_keeper.remove_tag(tag.name)
            except Exception as exception:
                handle_exception(exception)
                continue
            stats = self._calculate_stats_after_change()
            if stats is None:
                return
            self._model.pre_remove_item(tag)
            self._model.load_attribute_stats(stats)
            self._model.post_remove_item()
            any_deleted = True
        if any_deleted:
            self.event_data_changed()
            self._recalculate_data = False

    def _filter(self, pattern: str) -> None:
        if ("[" in pattern and "]" not in pattern) or "[]" in pattern:
            return
        self._proxy.setFilterWildcard(pattern)

    def _selection_changed(self) -> None:
        tags = self._model.get_selected_attributes()
        try:
            transactions = self._model.get_selected_attribute_transactions()
        except InvalidOperationError:
            show_transactions = False
        else:
            show_transactions = len(transactions) > 0
        is_tag_selected = len(tags) > 0
        is_one_tag_selected = len(tags) == 1
        self._view.enable_actions(
            is_tag_selected=is_tag_selected,
            is_one_tag_selected=is_one_tag_selected,
            show_transactions=show_transactions,
        )

    def _show_transactions(self) -> None:
        tag = self._model.get_selected_attributes()[0]
        transactions = self._model.get_selected_attribute_transactions()
        title = f"Tag Transactions - {tag.name}"
        self._transaction_table_form_presenter.event_data_changed.append(
            self._transaction_table_form_data_changed
        )
        self._transaction_table_form_presenter.event_form_closed.append(
            self._transaction_table_form_closed
        )
        self._transaction_table_form_presenter.show_data(
            transactions, title, self._view
        )

    def _transaction_table_form_data_changed(self, *_: Any, **__: Any) -> None:
        self._recalculate_data = True

    def _transaction_table_form_closed(self) -> None:
        if self._recalculate_data:
            self.reset_model()
        self._transaction_table_form_presenter.event_data_changed.remove(
            self._transaction_table_form_data_changed
        )
        self._transaction_table_form_presenter.event_form_closed.remove(
            self._transaction_table_form_closed
        )
