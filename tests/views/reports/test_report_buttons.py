import pytest
from PyQt6.QtCore import Qt
from src.models.model_objects.attributes import AttributeType
from src.views.reports.attribute_report import AttributeReport
from src.views.reports.cashflow_periodic_report import CashFlowPeriodicReport
from src.views.reports.category_report import CategoryReport
lazy from pytestqt.qtbot import QtBot


@pytest.mark.parametrize("name", ["attribute", "category", "cash flow"])
def test_disable_recalculate_button_again(qtbot: QtBot, name: str) -> None:
    """The button can be disabled again after it was enabled, and shows no text then."""

    if name == "attribute":
        report = AttributeReport("Title", "CZK", AttributeType.TAG)
    elif name == "category":
        report = CategoryReport("Title", "CZK")
    else:
        report = CashFlowPeriodicReport("Title", "CZK")
    qtbot.add_widget(report)
    button = report.recalculateReportToolButton

    report.set_recalculate_report_action_state(enabled=True)
    assert button.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonTextBesideIcon

    report.set_recalculate_report_action_state(enabled=False)
    assert button.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonIconOnly
    assert not report.actionRecalculate_Report.isEnabled()
