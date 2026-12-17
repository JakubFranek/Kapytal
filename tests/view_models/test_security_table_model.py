from pathlib import Path

from PyQt6.QtCore import QSortFilterProxyModel
from PyQt6.QtWidgets import QWidget
from src.presenters.form.security_form_presenter import SecurityFormPresenter
from src.utilities import constants
from src.view_models.security_table_model import SecurityTableModel
from src.views import icons
from src.views.forms.security_form import SecurityForm
from tests.models.test_record_keeper import (
    get_preloaded_record_keeper_with_various_transactions,
)
lazy from pytestqt.modeltest import ModelTester
lazy from pytestqt.qtbot import QtBot


def test_security_table_model(qtbot: QtBot, qtmodeltester: ModelTester) -> None:
    root_path = Path(__file__).parent.parent.parent
    constants.set_app_root_path(root_path)
    icons.setup()

    parent = QWidget()
    qtbot.add_widget(parent)
    security_form = SecurityForm(parent)
    record_keeper = get_preloaded_record_keeper_with_various_transactions()

    presenter = SecurityFormPresenter(view=security_form, record_keeper=record_keeper)
    returns = presenter._calculate_security_returns(record_keeper.securities)

    model = SecurityTableModel(
        view=security_form.securityTableView,
        proxy=QSortFilterProxyModel(),
    )
    model.load_securities(record_keeper.securities, returns)

    qtmodeltester.check(model)
