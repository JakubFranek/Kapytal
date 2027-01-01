import ctypes
import locale
import logging
import os
import sys
from pathlib import Path

from src.utilities.not_none import not_none


def setup_locale() -> None:
    """Setup application locale with fallbacks."""

    for loc in ["", os.environ.get("LANG", ""), "C.UTF-8", "C"]:
        if not loc:  # Skip empty strings
            continue
        try:
            locale.setlocale(locale.LC_ALL, loc)
            break
        except locale.Error:
            continue

    english_locales = [
        "en_GB",
        "en_GB.UTF-8",
        "en_US.UTF-8",
        "C",
    ]
    for locale_name in english_locales:
        try:
            locale.setlocale(locale.LC_TIME, locale_name)
            break
        except locale.Error:
            continue


setup_locale()

from PyQt6.QtCore import QLocale
from PyQt6.QtWidgets import QApplication, QStyleFactory
from src.models.json.custom_json_decoder import CustomJSONDecoder
from src.models.json.custom_json_encoder import CustomJSONEncoder
from src.models.user_settings import user_settings
from src.models.user_settings.user_settings_class import (
    get_locale_codes_for_number_format,
)
from src.presenters.main_presenter import MainPresenter
from src.utilities import constants
from src.utilities.logging_utils import remove_old_logs, setup_logging
from src.views import colors
from src.views.main_view import MainView
from src.views.utilities.handle_exception import (
    display_error_message,
    handle_uncaught_exception,
)


def main() -> None:
    # The following three lines are needed to make sure task bar icon works on Windows
    if os.name == "nt":
        myappid = f"Jakub_Franek.Kapytal.v{constants.VERSION}"  # arbitrary string
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(myappid)

    sys.excepthook = handle_uncaught_exception

    # Save Kapytal root path
    constants.set_app_root_path(Path(__file__).resolve().parent)

    setup_logging()
    damaged_settings_path = initialize_user_settings()
    remove_old_logs()  # must occur after setting init, as settings include log limits

    logging.debug("Creating QApplication")
    app = QApplication(sys.argv)
    app.setApplicationName("Kapytal")
    app.setApplicationVersion(constants.VERSION)

    # Setting LC_NUMERIC locale must be done after QApplication is created, otherwise
    # Qt overwrites it with system locale
    locale_qt = get_qt_locale()

    logging.debug("Setting QApplication font size to 10 pts")
    app.setStyleSheet("QWidget{font-size: 10pt;}")

    logging.debug("Setting Fusion style")
    app.setStyle(QStyleFactory.create("Fusion"))

    color_scheme = not_none(app.styleHints()).colorScheme()
    colors.color_scheme = color_scheme
    logging.debug(f"QApplication color scheme: '{color_scheme.name}'")

    logging.debug("Creating MainWindow")
    main_view = MainView()

    # the locale setting must be set right after creating MainView
    # else TransactionFilterForm spinboxes will not get correct locale
    logging.debug("Setting Qt locales")
    QLocale.setDefault(locale_qt)
    main_view.setLocale(locale_qt)

    logging.debug("Creating MainPresenter")
    main_presenter = MainPresenter(main_view, app)

    logging.debug("Showing MainView")
    main_view.showMaximized()

    app.processEvents()  # draw MainView so WelcomeDialog can be properly centered

    if damaged_settings_path is not None:
        display_error_message(
            "The settings could not be read, so Kapytal uses default settings. "
            "Please check them in Settings, especially the backup directories.\n\n"
            f"The damaged file was kept: {damaged_settings_path}",
            title="Warning",
        )

    if user_settings.settings.check_for_updates_on_startup:
        logging.debug("Checking for updates")
        main_presenter.check_for_updates()

    logging.debug("Showing Welcome dialog")
    main_presenter.show_welcome_dialog()

    logging.info("Executing QApplication, awaiting user input")
    app.exec()


def initialize_user_settings() -> Path | None:
    """Returns the path of the settings file if it is damaged."""

    user_settings.set_json_decoder(CustomJSONDecoder)
    user_settings.set_json_encoder(CustomJSONEncoder)
    return user_settings.initialize()


def get_qt_locale() -> QLocale:
    locale_codes_for_number_format = get_locale_codes_for_number_format(
        user_settings.settings.number_format
    )

    locale_qt = QLocale()
    for locale_code in locale_codes_for_number_format:
        try:
            logging.info(f"Setting locale.LC_NUMERIC to '{locale_code}'")
            locale.setlocale(locale.LC_NUMERIC, locale_code)
            locale_qt = QLocale(locale_code)
            break
        except locale.Error:
            logging.warning(
                f"Failed to set locale.LC_NUMERIC to '{locale_code}'"
                ", proceeding with next locale code"
            )
    else:
        logging.error(
            "Failed to set locale.LC_NUMERIC to any of "
            f"{locale_codes_for_number_format}"
        )
        locale.setlocale(locale.LC_NUMERIC, "")

    return locale_qt


if __name__ == "__main__":
    main()
