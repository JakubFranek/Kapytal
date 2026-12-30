import pytest
from src.models.record_keeper import RecordKeeper
from tests.models.test_assets.example_record_keeper import create_example_record_keeper
from tests.qt_fixtures import _icons, _isolated_events

__all__ = ["_icons", "_isolated_events"]


@pytest.fixture
def record_keeper() -> RecordKeeper:
    return create_example_record_keeper()


@pytest.fixture
def record_keeper_similar_groups() -> RecordKeeper:
    """The groups Bank, Old Bank and Savings with a cash and a security account."""

    rk = RecordKeeper()
    rk.add_currency("CZK", 2)
    for name in ("Bank", "Old Bank", "Savings"):
        rk.add_account_group(name)
        rk.add_cash_account(f"{name}/Cash", "CZK", 0, "")
        rk.add_security_account(f"{name}/Stocks")
    return rk
