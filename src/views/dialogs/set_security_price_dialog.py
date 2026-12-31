import logging
lazy from datetime import date
lazy from decimal import Decimal

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QAbstractButton, QDialogButtonBox, QWidget
from src.models.user_settings import user_settings
from src.utilities.not_none import not_none
from src.views import icons
from src.views.base_classes.custom_dialog import CustomDialog
from src.views.ui_files.dialogs.Ui_set_security_price_dialog import (
    Ui_SetSecurityPriceDialog,
)
from src.views.utilities.helper_functions import (
    convert_datetime_format_to_qt,
    get_spinbox_value_as_decimal,
    set_spinbox_value,
)


class SetSecurityPriceDialog(CustomDialog, Ui_SetSecurityPriceDialog):
    signal_ok = pyqtSignal()

    def __init__(
        self,
        date_: date,
        max_date: date,
        value: Decimal,
        security_name: str,
        currency_code: str,
        parent: QWidget | None = None,
        *,
        edit: bool,
    ) -> None:
        super().__init__(parent)
        self.setupUi(self)
        self.setWindowIcon(icons.set_security_price)

        self._edit = edit
        if edit:
            self.setWindowTitle(f"Edit {security_name} price")
            self._original_date = date_
        else:
            self.setWindowTitle(f"Add {security_name} price")

        self.priceDoubleSpinBox.setMaximum(1_000_000_000_000)
        decimals = max(9, user_settings.settings.amount_per_share_decimals)
        set_spinbox_value(self.priceDoubleSpinBox, value, decimals)
        self.priceDoubleSpinBox.setSuffix(" " + currency_code)
        self.dateEdit.setDate(date_)
        self.dateEdit.setMaximumDate(max_date)

        self.buttonBox.clicked.connect(self._handle_button_box_click)

        display_format = convert_datetime_format_to_qt(
            user_settings.settings.general_date_format
        )
        self.dateEdit.setDisplayFormat(display_format)
        not_none(self.dateEdit.calendarWidget()).setFirstDayOfWeek(Qt.DayOfWeek.Monday)

        self.priceDoubleSpinBox.setFocus()

    @property
    def value(self) -> Decimal:
        return get_spinbox_value_as_decimal(self.priceDoubleSpinBox)

    @property
    def date_(self) -> date:
        return self.dateEdit.date().toPyDate()

    @property
    def original_date(self) -> date:
        return self._original_date

    @property
    def edit(self) -> bool:
        return self._edit

    def _handle_button_box_click(self, button: QAbstractButton) -> None:
        role = self.buttonBox.buttonRole(button)
        if role == QDialogButtonBox.ButtonRole.AcceptRole:
            self.signal_ok.emit()
        elif role == QDialogButtonBox.ButtonRole.RejectRole:
            self.reject()
        else:
            raise ValueError("Unknown role of the clicked button in the ButtonBox")

    def reject(self) -> None:
        logging.debug(f"Closing {self.__class__.__name__}")
        return super().reject()
