from unittest.mock import Mock

from src.models.statistics.net_worth_stats import calculate_asset_stats
from src.view_models.asset_type_tree_model import AssetTypeTreeModel
from tests.view_models.get_rows import SORT_ROLE, get_headers, get_rows
lazy from pytestqt.modeltest import ModelTester
lazy from src.models.record_keeper import RecordKeeper


def test_contents(record_keeper: RecordKeeper, qtmodeltester: ModelTester) -> None:
    """Accounts are grouped by currency, or by security type and security."""

    model = AssetTypeTreeModel(Mock(), Mock())
    model.load_data(
        calculate_asset_stats(record_keeper.accounts, record_keeper.get_currency("CZK"))
    )
    assert get_headers(model) == ["Name", "Native Balance", "Base Balance"]
    assert get_rows(model) == [
        ["Currencies", None, "11,116.00 CZK"],
        ["CZK", None, "8,100.00 CZK"],
        ["Bank/Crowns", None, "8,100.00 CZK"],
        ["EUR", "116.00 EUR", "3,016.00 CZK"],
        ["Bank/Euros", "116.00 EUR", "3,016.00 CZK"],
        ["Securities", None, "2,496.00 CZK"],
        ["ETF", None, "2,496.00 CZK"],
        ["World", "96.00 EUR", "2,496.00 CZK"],
        ["Broker", "60.00 EUR", "1,560.00 CZK"],
        ["Broker 2", "36.00 EUR", "936.00 CZK"],
    ]
    assert get_rows(model, SORT_ROLE)[3:6] == [
        ["EUR", 116.0, 3016.0],
        ["Bank/Euros", 116.0, 3016.0],
        ["Securities", None, 2496.0],
    ]
    qtmodeltester.check(model)
