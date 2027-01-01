from PyQt6.QtWidgets import QFileDialog, QWidget
from src.views.dialogs.import_transactions_dialog import ImportTransactionsDialog
from src.views.dialogs.load_data_dialog import LoadDataDialog
lazy import pytest
lazy from pytestqt.qtbot import QtBot


def test_cancelling_file_picker_keeps_path(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The path chosen earlier stays if the user opens the picker again and cancels."""

    parent = QWidget()
    qtbot.add_widget(parent)
    import_dialog = ImportTransactionsDialog(parent, [])
    load_dialog = LoadDataDialog(parent, "Title")
    actions = {
        import_dialog.actionSelect_Transaction_Data_File: (
            import_dialog.transactionDataLineEdit
        ),
        import_dialog.actionSelect_Import_Profile_File: (
            import_dialog.importProfileLineEdit
        ),
        import_dialog.actionSelect_Payee_Mapping_File: (
            import_dialog.payeeMappingLineEdit
        ),
        load_dialog.actionSelect_File: load_dialog.pathLineEdit,
    }

    for path in ("/data.csv", ""):
        monkeypatch.setattr(
            QFileDialog, "getOpenFileName", lambda *_, path=path, **__: (path, "")
        )
        for action, line_edit in actions.items():
            action.trigger()
            assert line_edit.text() == "/data.csv"
