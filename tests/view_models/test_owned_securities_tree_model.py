from PyQt6.QtCore import QSortFilterProxyModel
from PyQt6.QtWidgets import QTreeView, QWidget
from src.models.statistics.security_stats import SecurityStatsData
from src.view_models.securities_overview_tree_model import SecuritiesOverviewTreeModel
from tests.models.test_record_keeper import (
    get_preloaded_record_keeper_with_various_transactions,
)
lazy from pytestqt.modeltest import ModelTester
lazy from pytestqt.qtbot import QtBot


def test_owned_securities_tree_model(qtbot: QtBot, qtmodeltester: ModelTester) -> None:
    parent = QWidget()
    qtbot.add_widget(parent)
    view = QTreeView(parent)
    record_keeper = get_preloaded_record_keeper_with_various_transactions()

    proxy = QSortFilterProxyModel(parent)
    model = SecuritiesOverviewTreeModel(
        tree_view=view,
        proxy=proxy,
    )
    model.load_data(
        SecurityStatsData(
            record_keeper.securities,
            record_keeper.security_accounts,
            record_keeper.base_currency,
        )
    )
    proxy.setSourceModel(model)
    view.setModel(proxy)

    qtmodeltester.check(model)
