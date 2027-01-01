import csv
import json
import logging
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
lazy from collections.abc import Collection

from src.models.custom_exceptions import NotFoundError
from src.models.model_objects.attributes import CategoryType
from src.models.model_objects.cash_objects import CashAccount, CashTransactionType
from src.models.model_objects.currency_objects import CurrencyError
from src.models.user_settings import user_settings
from src.presenters.dialog.transaction_dialog_presenter import (
    TransactionDialogPresenter,
)
from src.presenters.utilities.handle_exception import handle_exception
from src.views.dialogs.import_transactions_dialog import ImportTransactionsDialog
from src.views.utilities.handle_exception import display_error_message
lazy from src.models.model_objects.currency_objects import Currency

MAX_DISPLAYED_ERRORS = 10


@dataclass(frozen=True)
class _Row:
    description: str
    datetime_: datetime
    amount: Decimal
    payee: str
    category: str
    tag: str
    iban_account_path: str  # empty if the IBAN does not belong to any Cash Account


class ImportTransactionsDialogPresenter(TransactionDialogPresenter):
    def run_dialog(self) -> None:
        logging.debug("Running ImportTransactionsDialog")
        if len(self._record_keeper.cash_accounts) == 0:
            display_error_message(
                "Create at least one Cash Account before importing Transactions.",
                title="Warning",
            )
            return

        account_paths = [account.path for account in self._record_keeper.cash_accounts]
        self._dialog = ImportTransactionsDialog(self._parent_view, account_paths)

        self._dialog.signal_ok.connect(self._import_transactions)

        self._dialog.exec()

    def _import_transactions(self) -> None:
        cash_account_path = self._dialog.cash_account
        try:
            currency = self._record_keeper.get_account(
                cash_account_path, CashAccount
            ).currency
        except NotFoundError:
            display_error_message(
                f"Could not find Cash Account at {cash_account_path}.",
                title="Error",
            )
            return

        path_transaction_data = Path(self._dialog.path_transaction_data)
        path_import_profile = Path(self._dialog.path_import_profile)
        path_payee_map = self._dialog.path_payee_mapping

        if not path_transaction_data.exists():
            display_error_message(
                f"Could not find transaction data at {path_transaction_data}.",
                title="Error",
            )
            return

        try:
            profile_dict = _read_json(path_import_profile)
            payee_map = _read_json(Path(path_payee_map)) if path_payee_map else {}
            column_dict = profile_dict["columns"]
            csv_rows = _read_csv(path_transaction_data, profile_dict)
        except Exception as exception:
            handle_exception(exception)
            return

        rows: list[tuple[int, _Row]] = []
        errors: list[str] = []
        for line, csv_row in csv_rows:
            try:
                row = self._parse_row(csv_row, column_dict, payee_map, currency)
            except Exception as exception:
                errors.append(_describe_error(line, exception))
                continue
            if row.amount == 0:
                logging.info(f"Skipping line {line}, its amount is zero")
                continue
            rows.append((line, row))

        if errors:
            _display_row_errors(errors)
            return
        if not rows:
            display_error_message(
                "There are no Transactions to import in the selected file.",
                title="Warning",
            )
            return

        if not self._add_rows(rows, currency, cash_account_path):
            return

        self.event_pre_add(len(rows))
        self.event_update_model()
        self.event_post_add()
        self._dialog.close()
        self.event_data_changed()

    def _parse_row(
        self,
        csv_row: list[str],
        column_dict: dict[str, Any],
        payee_map: dict[str, str],
        currency: Currency,
    ) -> _Row:
        date_str = _parse_field(csv_row, column_dict["date"])
        datetime_ = _parse_date(date_str, column_dict["date"])
        amount = _parse_amount(
            _parse_field(csv_row, column_dict["amount"]), column_dict["amount"]
        )
        payee = _parse_field(csv_row, column_dict["payee"])

        iban = _parse_field(csv_row, column_dict["iban"])
        iban_account = self._get_account_from_iban(iban) if iban else None
        if iban_account is not None and iban_account.currency != currency:
            raise CurrencyError(
                f"This is a transfer between {currency.code} and "
                f"'{iban_account.path}', which uses {iban_account.currency.code}. The "
                "file contains only one of the two amounts, so please remove the line "
                "and add the Cash Transfer manually."
            )

        return _Row(
            description=_parse_field(csv_row, column_dict["description"]),
            datetime_=datetime_,
            amount=amount,
            payee=payee_map.get(payee, payee),  # Replace payee with mapped payee
            category=_parse_field(csv_row, column_dict["category"]),
            tag=_parse_field(csv_row, column_dict["tag"]),
            iban_account_path=iban_account.path if iban_account is not None else "",
        )

    def _add_rows(
        self, rows: Collection[tuple[int, _Row]], currency: Currency, account_path: str
    ) -> bool:
        """Adds all rows, or none of them if any row is refused."""

        line = 0  # the line being added, needed for the error message
        try:
            with self._record_keeper.removing_new_items_on_error():
                n_before = len(self._record_keeper.transactions)
                try:
                    for line, row in rows:  # noqa: B007
                        self._add_row(row, currency, account_path)
                except Exception:
                    added = self._record_keeper.transactions[n_before:]
                    self._record_keeper.remove_transactions([t.uuid for t in added])
                    raise
        except Exception as exception:
            logging.exception(f"Adding line {line} failed, import is reverted")
            _display_row_errors([_describe_error(line, exception)])
            return False
        return True

    def _add_row(self, row: _Row, currency: Currency, account_path: str) -> None:
        if row.iban_account_path:
            # IBAN account found, this is going to be a Cash Transfer
            self._add_cash_transfer(
                description=row.description,
                datetime_=row.datetime_,
                amount=row.amount,
                currency=currency,
                cash_account_path=account_path,
                iban_account_path=row.iban_account_path,
                tag=row.tag,
            )
        else:
            # IBAN account not found, this is going to be a Cash Transaction
            self._add_cash_transaction(
                description=row.description,
                datetime_=row.datetime_,
                amount=row.amount,
                currency=currency,
                cash_account_path=account_path,
                payee=row.payee,
                category=row.category,
                tag=row.tag,
            )

    def _get_account_from_iban(self, iban: str) -> CashAccount | None:
        for account in self._record_keeper.cash_accounts:
            if account.iban == iban:
                return account
        return None

    def _add_cash_transaction(
        self,
        description: str,
        datetime_: datetime,
        amount: Decimal,
        currency: Currency,
        cash_account_path: str,
        payee: str,
        category: str,
        tag: str,
    ) -> None:
        if amount < 0:
            transaction_type = CashTransactionType.EXPENSE
        else:
            transaction_type = CashTransactionType.INCOME

        try:
            self._record_keeper.get_category(category)
        except NotFoundError:
            logging.info(
                f"Adding Category: path={category}, type={CategoryType.DUAL_PURPOSE}"
            )
            self._record_keeper.add_category(category, CategoryType.DUAL_PURPOSE)

        logging.info(
            f"Adding CashTransaction: {datetime_.strftime('%Y-%m-%d')}, "
            f"{description=}, type={transaction_type.name}, "
            f"{cash_account_path=}, {payee=}, "
            f"amount={amount!s} {currency.code}, "
            f"{category=}, {tag=}"
        )

        self._record_keeper.add_cash_transaction(
            description=description,
            datetime_=datetime_,
            transaction_type=transaction_type,
            account_path=cash_account_path,
            payee_name=payee,
            category_path_amount_pairs=((category, abs(amount)),),
            tag_name_amount_pairs=((tag, abs(amount)),),
        )

    def _add_cash_transfer(
        self,
        description: str,
        datetime_: datetime,
        amount: Decimal,
        currency: Currency,
        cash_account_path: str,
        iban_account_path: str,
        tag: str,
    ) -> None:
        if amount < 0:
            sender_path = cash_account_path
            recipient_path = iban_account_path
        else:
            sender_path = iban_account_path
            recipient_path = cash_account_path

        logging.info(
            f"Adding CashTransfer: {datetime_.strftime('%Y-%m-%d')}, "
            f"{description=}, sender={sender_path}, "
            f"sent={amount} {currency.code}, recipient={recipient_path}, "
            f"received={amount} {currency.code}, {tag=}"
        )

        self._record_keeper.add_cash_transfer(
            description=description,
            datetime_=datetime_,
            account_sender_path=sender_path,
            account_recipient_path=recipient_path,
            amount_sent=abs(amount),
            amount_received=abs(amount),
            tag_names=(tag,),
        )


def _read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(path)
    with path.open(encoding="utf-8-sig") as import_profile_file:
        return json.load(import_profile_file)


def _read_csv(path: Path, profile: dict[str, Any]) -> list[tuple[int, list[str]]]:
    """Returns the rows which are not empty, with their line numbers."""

    with path.open(encoding=profile["encoding"], newline="") as file:
        reader = csv.reader(
            file,
            delimiter=profile["column_delimiter"],
            quotechar=profile["quote_char"],  # TODO: test this
        )
        if profile["has_header"]:
            next(reader, None)
        return [
            (reader.line_num, row)
            for row in reader
            if any(field.strip() for field in row)
        ]


def _describe_error(line: int, exception: Exception) -> str:
    return f"Line {line}: {type(exception).__name__}: {exception}"


def _display_row_errors(errors: list[str]) -> None:
    text = "\n".join(errors[:MAX_DISPLAYED_ERRORS])
    if len(errors) > MAX_DISPLAYED_ERRORS:
        text += f"\n... and {len(errors) - MAX_DISPLAYED_ERRORS} more"
    display_error_message(f"No Transactions were imported.\n\n{text}", title="Error")


def _parse_field(csv_row: list[str], profile: dict[str, Any]) -> str:
    # Constant value
    if "constant" in profile:
        return profile["constant"]

    # Multiple indices
    if "indices" in profile:
        if "join_with" in profile:  # Join non-empty strings from multiple indices
            return profile["join_with"].join(
                [
                    csv_row[i].strip()
                    for i in profile["indices"]
                    if i < len(csv_row) and csv_row[i].strip() != ""
                ]
            )

        # Use the first index which is not empty, and ignore the rest
        for i in profile["indices"]:
            if i < len(csv_row) and csv_row[i].strip() != "":
                return csv_row[i].strip()
        if "fallback" in profile:
            return profile["fallback"]
        raise ValueError("No non-empty index found")

    # Single index
    if "index" in profile:
        i = profile["index"]
        if i >= len(csv_row):
            raise ValueError(f"Index {i} out of range")
        return csv_row[i].strip()

    raise ValueError(f"Invalid profile: {profile}")


def _parse_amount(raw: str, profile: dict[str, Any]) -> Decimal:
    raw = raw.strip()
    raw = raw.replace(profile.get("thousand_separator", ""), "")
    raw = raw.replace(profile.get("decimal_separator", "."), ".")
    return Decimal(raw)


def _parse_date(raw: str, profile: dict[str, Any]) -> datetime:
    date_format = profile["format"]
    return datetime.strptime(raw.strip(), date_format).replace(
        tzinfo=user_settings.settings.time_zone
    )
