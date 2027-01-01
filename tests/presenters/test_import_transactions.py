import json
from datetime import datetime
from decimal import Decimal
from unittest.mock import Mock
from zoneinfo import ZoneInfo
lazy from pathlib import Path

import pytest
from src.models.model_objects.attributes import CategoryType
from src.models.record_keeper import RecordKeeper
from src.models.user_settings import user_settings
from src.presenters.dialog import import_transactions_presenter
from src.presenters.dialog.import_transactions_presenter import (
    ImportTransactionsDialogPresenter,
)

PROFILE = {
    "column_delimiter": ";",
    "quote_char": '"',
    "encoding": "utf-8",
    "has_header": True,
    "columns": {
        "date": {"index": 0, "format": "%d.%m.%Y"},
        "amount": {"index": 1},
        "iban": {"index": 2},
        "category": {"index": 3},
        "description": {"constant": ""},
        "payee": {"constant": "Payee"},
        "tag": {"constant": "imported"},
    },
}
HEADER = "date;amount;iban;category\n"
IBAN_CZK = "CZ6508000000192000145399"
IBAN_EUR = "DE89370400440532013000"


class Importer:
    """Runs the import with a fake dialog and records what the user would see."""

    def __init__(self, folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.record_keeper = RecordKeeper()
        self.record_keeper.add_currency("CZK", 2)
        self.record_keeper.add_currency("EUR", 2)
        self.record_keeper.add_cash_account("Main", "CZK", 1000, "")
        self.record_keeper.add_cash_account("Savings", "CZK", 1000, IBAN_CZK)
        self.record_keeper.add_cash_account("Euro", "EUR", 1000, IBAN_EUR)
        self.record_keeper.add_category("Salary", CategoryType.INCOME)
        self.errors: list[str] = []
        monkeypatch.setattr(
            import_transactions_presenter,
            "display_error_message",
            lambda text, *_, **__: self.errors.append(text),
        )
        monkeypatch.setattr(
            import_transactions_presenter,
            "handle_exception",
            lambda exception: self.errors.append(repr(exception)),
        )
        self.pre_add, self.data_changed = Mock(), Mock()
        self._folder = folder
        (folder / "payees.json").write_text("{}")
        self.payee_mapping = str(folder / "payees.json")

    def run(self, csv: str | bytes, **profile: object) -> None:
        data = csv if isinstance(csv, bytes) else csv.encode()
        (self._folder / "data.csv").write_bytes(data)
        profile = {k: v for k, v in (PROFILE | profile).items() if v is not None}
        (self._folder / "profile.json").write_text(json.dumps(profile))
        presenter = ImportTransactionsDialogPresenter(Mock(), self.record_keeper)
        presenter.event_pre_add.append(self.pre_add)
        presenter.event_data_changed.append(self.data_changed)
        self.dialog = Mock(
            cash_account="Main",
            path_transaction_data=str(self._folder / "data.csv"),
            path_import_profile=str(self._folder / "profile.json"),
            path_payee_mapping=self.payee_mapping,
        )
        presenter._dialog = self.dialog
        presenter._import_transactions()

    def assert_nothing_imported(self, *expected_in_error: str) -> None:
        assert len(self.errors) == 1
        for text in expected_in_error:
            assert text in self.errors[0]
        assert self.record_keeper.transactions == ()
        balances = {
            account.get_balance(account.currency).value_rounded
            for account in self.record_keeper.cash_accounts
        }
        assert balances == {Decimal(1000)}
        self.pre_add.assert_not_called()
        self.dialog.close.assert_not_called()  # the user can correct the file


@pytest.fixture
def importer(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Importer:
    return Importer(tmp_path, monkeypatch)


def test_import(importer: Importer) -> None:
    """Transactions and a transfer between accounts of the same currency are added."""

    importer.run(
        f"{HEADER}01.02.2024;-10.50;;Food\n"
        f"02.02.2024;300;;Salary\n03.02.2024;-20;{IBAN_CZK};Food\n"
    )

    assert importer.errors == []
    czk = importer.record_keeper.get_currency("CZK")
    _, main, savings = importer.record_keeper.cash_accounts
    assert main.get_balance(czk).value_rounded == Decimal("1269.50")
    assert savings.get_balance(czk).value_rounded == 1020
    importer.pre_add.assert_called_once_with(3)
    importer.data_changed.assert_called_once()
    importer.dialog.close.assert_called_once()


@pytest.mark.parametrize(
    ("csv", "profile", "error"),
    [
        (HEADER.encode() + b"01.02.2024;10;;A\n\xff", {}, "UnicodeDecodeError"),
        ("", {}, "no Transactions"),
        (HEADER, {}, "no Transactions"),
        (HEADER, {"encoding": "unknown"}, "LookupError"),
        (HEADER, {"encoding": None}, "KeyError"),
        (HEADER, {"has_header": None}, "KeyError"),
        (HEADER, {"column_delimiter": "too long"}, "TypeError"),
        (f"{HEADER}01.02.2024;10;;{'x' * 200_000}", {}, "Error("),  # csv.Error
    ],
)
def test_unreadable_file(
    importer: Importer, csv: str | bytes, profile: dict[str, object], error: str
) -> None:
    """A file or profile which cannot be read shows a message and changes nothing."""

    importer.run(csv, **profile)

    importer.assert_nothing_imported(error)


def test_invalid_rows(importer: Importer) -> None:
    """All invalid rows are listed with their line numbers before anything is added."""

    importer.run(
        f"{HEADER}01.02.2024;10;;Food\nyesterday;10;;Food\n"
        "\n01.02.2024;ten;;Food\n01.02.2024\n"
    )

    importer.assert_nothing_imported("Line 3", "yesterday", "Line 5", "Line 6")
    assert "Line 2" not in importer.errors[0]
    assert "Line 4" not in importer.errors[0]


def test_failure_while_adding(importer: Importer) -> None:
    """If the model refuses a row, the rows added before it are removed again, and so
    are their new payees, categories and tags."""

    importer.run(
        f"{HEADER}01.02.2024;10;;Food\n01.02.2024;-5;{IBAN_CZK};Food\n"
        "02.02.2024;-10;;Salary\n"  # an expense in an income category
    )

    importer.assert_nothing_imported("Line 4")
    record_keeper = importer.record_keeper
    assert [category.path for category in record_keeper.categories] == ["Salary"]
    assert record_keeper.payees == ()
    assert record_keeper.tags == ()
    importer.data_changed.assert_not_called()


def test_blank_and_zero_rows_are_skipped(importer: Importer) -> None:
    """Rows which do not describe any payment do not stop the import."""

    importer.run(f"{HEADER}\n01.02.2024;10;;Food\n;;;\n02.02.2024;0.00;;Food\n\n")

    assert importer.errors == []
    assert len(importer.record_keeper.transactions) == 1


def test_transfer_between_currencies(importer: Importer) -> None:
    """The received amount is unknown, so it must not be copied from the sent one."""

    importer.run(f"{HEADER}01.02.2024;-1000;{IBAN_EUR};Food\n")

    importer.assert_nothing_imported("Line 2", "Euro", "CZK", "EUR")


def test_date_is_in_the_time_zone_from_settings(
    importer: Importer, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The date must stay the same in any time zone, and the current settings must be
    used instead of the default ones."""

    time_zone = ZoneInfo("Pacific/Kiritimati")  # UTC+14
    monkeypatch.setattr(user_settings, "settings", Mock(time_zone=time_zone))

    importer.run(f"{HEADER}01.02.2024;10;;Food\n")

    (transaction,) = importer.record_keeper.transactions
    assert transaction.datetime_ == datetime(2024, 2, 1, tzinfo=time_zone)


def test_payee_mapping_is_optional(importer: Importer) -> None:
    """The user guide says that this file does not have to be selected."""

    importer.payee_mapping = ""

    importer.run(f"{HEADER}01.02.2024;-10;;Food\n")

    assert importer.errors == []
    (transaction,) = importer.record_keeper.cash_transactions
    assert transaction.payee.name == "Payee"
