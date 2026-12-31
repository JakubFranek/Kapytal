import base64
import json
import logging
import os
import shutil
import sys
from datetime import datetime
from enum import Enum, auto
from pathlib import Path
from typing import Any
lazy from collections.abc import Callable

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
from PyQt6.QtCore import QObject, QThread, pyqtSignal
from PyQt6.QtWidgets import QApplication
from src.models.json.custom_json_decoder import CustomJSONDecoder
from src.models.json.custom_json_encoder import CustomJSONEncoder
from src.models.record_keeper import RecordKeeper
from src.models.user_settings import user_settings
from src.presenters.utilities.event import Event
from src.presenters.utilities.handle_exception import handle_exception
from src.utilities import constants
from src.utilities.atomic_write import write_atomically
from src.utilities.general import backup_json_file
from src.views.dialogs.busy_dialog import create_multi_step_busy_indicator
from src.views.dialogs.password_dialog import PasswordDialog
from src.views.utilities.handle_exception import display_error_message
lazy from src.views.main_view import MainView

MAX_RECENT_FILES = 10


class FileOperation(Enum):
    LOAD = auto()
    SAVE = auto()


class EncryptionSession:
    def __init__(self) -> None:
        self._key_cache: dict[str, bytes] = {}
        self._password_bytes: bytes | None = None

    @property
    def is_password_set(self) -> bool:
        return self._password_bytes is not None

    @property
    def password(self) -> str | None:
        return self._password_bytes

    @password.setter
    def password(self, password: str) -> None:
        self._password_bytes = password.encode()

    def clear_password_cache(self) -> None:
        self._key_cache.clear()
        self._password_bytes = None

    def _derive_key(self, salt: bytes) -> bytes:
        if self._password_bytes is None:
            raise ValueError("Password not set")
        # Cache key per salt + password combination to avoid re-deriving
        cache_hex = (salt + self._password_bytes).hex()
        if cache_hex not in self._key_cache:
            kdf = Scrypt(salt=salt, length=32, n=2**14, r=8, p=1)
            self._key_cache[cache_hex] = kdf.derive(self._password_bytes)
        return self._key_cache[cache_hex]

    def encrypt(self, data: dict) -> bytes:
        plaintext = json.dumps(data, cls=CustomJSONEncoder, ensure_ascii=False).encode(
            "utf-8"
        )
        salt = os.urandom(16)
        key = self._derive_key(salt)
        aesgcm = AESGCM(key)
        nonce = os.urandom(12)
        ciphertext = aesgcm.encrypt(nonce=nonce, data=plaintext, associated_data=None)
        return base64.b64encode(salt + nonce + ciphertext)

    def decrypt(self, encrypted_bytes: bytes) -> dict[str, Any]:
        raw = base64.b64decode(encrypted_bytes)
        salt, nonce, ciphertext = raw[:16], raw[16:28], raw[28:]
        key = self._derive_key(salt)
        aesgcm = AESGCM(key)
        plaintext = aesgcm.decrypt(nonce, ciphertext, None)
        return json.loads(plaintext.decode("utf-8"), cls=CustomJSONDecoder)


class LoadFileWorker(QObject):
    finished = pyqtSignal()
    failed = pyqtSignal()
    progress = pyqtSignal(int)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.path: Path
        self.as_template: bool
        self.encryption_session: EncryptionSession

    def run(self) -> None:
        try:
            if self.encryption_session.is_password_set:
                self.data = self._load_encrypted_json()
            else:
                self.data = self._load_unencrypted_json()
            logging.disable(logging.INFO)  # suppress logging of object creation
            try:
                self.record_keeper = RecordKeeper.deserialize(
                    self.data["data"],
                    progress_callable=self._progress,
                )
            finally:
                logging.disable(logging.NOTSET)
            self.finished.emit()
        except Exception as exc:
            self.exception = exc
            self.failed.emit()

    def _load_encrypted_json(self) -> dict[str, Any]:
        with self.path.open(mode="rb") as file:
            return self.encryption_session.decrypt(file.read())

    def _load_unencrypted_json(self) -> dict[str, Any]:
        with self.path.open(mode="r", encoding="UTF-8") as file:
            return json.load(file, cls=CustomJSONDecoder)

    def _progress(self, progress: int) -> None:
        self.progress.emit(progress)


class SaveFileWorker(QObject):
    finished = pyqtSignal()
    failed = pyqtSignal()
    progress = pyqtSignal(int)
    status_text = pyqtSignal(str)
    progress_unknown = pyqtSignal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.path: Path
        self.record_keeper: RecordKeeper
        self.encryption_session: EncryptionSession

    def run(self) -> None:
        try:
            self.status_text.emit("Serializing data...")
            data = {
                "version": constants.VERSION,
                "datetime_saved": datetime.now(user_settings.settings.time_zone),
                "data": self.record_keeper.serialize(self._progress),
            }
            self.progress_unknown.emit()
            if self.encryption_session.is_password_set:
                self._save_encrypted_json(data)
            else:
                self._save_json(data)
            self.finished.emit()
        except Exception as exc:
            self.exception = exc
            self.failed.emit()

    def _save_json(self, data: dict) -> None:
        text = json.dumps(data, cls=CustomJSONEncoder, ensure_ascii=False)
        self.status_text.emit("Writing to file...")
        write_atomically(self.path, text.encode("UTF-8"))

    def _save_encrypted_json(self, data: dict) -> None:
        self.status_text.emit("Encrypting data...")
        encrypted_bytes = self.encryption_session.encrypt(data)
        self.status_text.emit("Writing to file...")
        write_atomically(self.path, encrypted_bytes)

    def _progress(self, progress: int) -> None:
        self.progress.emit(progress)


class FilePresenter:
    event_load_record_keeper = Event()

    def __init__(self, view: MainView, record_keeper: RecordKeeper) -> None:
        self._view = view
        self._initialize_recent_paths()
        self.load_record_keeper(record_keeper)
        self._encryption_session = EncryptionSession()
        self._is_operation_running = False

        # File path initialization
        self._current_file_path: Path | None = None
        self.update_unsaved_changes(unsaved_changes=False)

        self.create_demo_template_files()

    @property
    def recent_file_paths(self) -> tuple[Path, ...]:
        return tuple(self._recent_paths)

    @property
    def unsaved_changes(self) -> bool:
        return self._unsaved_changes

    def load_record_keeper(self, record_keeper: RecordKeeper) -> None:
        self._record_keeper = record_keeper

    def save_to_file(
        self,
        record_keeper: RecordKeeper,
        *,
        save_as: bool,
        callback: Callable | None = None,
    ) -> bool:
        logging.debug("Save to file initiated")
        if self._is_operation_running:
            logging.warning("Save to file refused: another operation is running")
            return False

        path = self._current_file_path
        if save_as is True or path is None:
            logging.debug("Asking the user for destination path")
            file_path = self._view.get_save_path()
            if not file_path:
                logging.info("Save to file cancelled: invalid or no file path received")
                return False
            path = Path(file_path)

        encryption_session = self._get_encryption_session(path, FileOperation.SAVE)
        if encryption_session is None:
            return False  # Password required, but not provided

        logging.debug(f"Saving to file: {path}")
        self._save_to_file(record_keeper, path, encryption_session, callback=callback)
        return True

    def load_from_file(
        self, path: str | Path | None = None, *, as_template: bool = False
    ) -> bool:
        """A file loaded as a template is never written to. The user must choose
        where to save the data."""

        logging.debug("Load from file initiated")
        if self._is_operation_running:
            logging.warning("Load from file refused: another operation is running")
            return False

        if not self.check_for_unsaved_changes(
            "Load File",
            callback=lambda: self.load_from_file(path, as_template=as_template),
        ):
            return False
        if path is None:
            logging.debug("Asking user for file path")
            path = self._view.get_open_path()
            if not path:
                logging.info(
                    "Load from file cancelled: invalid or no file path received"
                )
                return False

        path = Path(path).absolute()
        logging.debug(f"File path: {path}")
        if not path.exists():
            self._remove_recent_path(path)
            display_error_message(f"File does not exist: {path}")
            return False

        encryption_session = self._get_encryption_session(path, FileOperation.LOAD)
        if encryption_session is None:
            return False  # Password required, but not provided

        self._open_file(path, encryption_session, as_template=as_template)
        return True

    def load_most_recent_file(self) -> bool:
        logging.debug("Load most recent file initiated")
        if not self.check_for_unsaved_changes(
            "Load Most Recent File", callback=self.load_most_recent_file
        ):
            return False
        if len(self._recent_paths) == 0:
            logging.info("Load most recent file cancelled: no recent files")
            return False
        recent_path = self._recent_paths[0]
        return self.load_from_file(recent_path)

    def create_new_file(self) -> None:
        if self._is_operation_running:
            logging.warning("New File refused: another operation is running")
            return

        if (
            self.check_for_unsaved_changes("New File", callback=self.create_new_file)
            is False
        ):
            return
        logging.info("Creating New File, resetting to clean state")
        self.event_load_record_keeper(RecordKeeper())
        self._current_file_path = None
        self._encryption_session = EncryptionSession()
        self.update_unsaved_changes(unsaved_changes=False)

    def update_unsaved_changes(self, *, unsaved_changes: bool) -> None:
        self._unsaved_changes = unsaved_changes
        self._view.set_save_status(
            self._current_file_path, unsaved=self._unsaved_changes
        )

    def check_for_unsaved_changes(
        self, operation: str, callback: Callable | None = None
    ) -> bool:
        """True: proceed \n False: abort"""

        if not self._unsaved_changes:
            return True

        logging.info(
            f"Operation '{operation}' called with unsaved changes, asking the "
            "user for instructions"
        )
        reply = self._view.ask_save_before_close()
        if reply is True:
            save_started = self.save_to_file(
                self._record_keeper, save_as=False, callback=callback
            )
            if save_started:
                logging.debug(
                    f"Save started, operation '{operation}' will continue afterwards"
                )
            else:
                logging.info(f"Save cancelled, aborting operation '{operation}'")
            return False
        if reply is False:
            logging.info(f"Save rejected, proceeding with operation '{operation}'")
            return True
        logging.info(f"Operation '{operation}' cancelled")
        return False

    def _open_file(
        self,
        path: Path,
        encryption_session: EncryptionSession,
        *,
        as_template: bool,
    ) -> None:
        self._busy_indicator = create_multi_step_busy_indicator(
            self._view, "Loading data, please wait...", 100, "Deserializing data..."
        )
        self._thread = QThread()
        self._worker = LoadFileWorker()
        self._worker.moveToThread(self._thread)
        self._worker.path = path
        self._worker.as_template = as_template
        self._worker.encryption_session = encryption_session
        self._thread.started.connect(self._worker.run)
        self._worker.finished.connect(self._file_load_completed)
        self._worker.failed.connect(self._worker_operation_failed)
        self._worker.progress.connect(self._update_load_progress)
        self._view.set_item_view_update_state(enabled=False)
        self._is_operation_running = True
        self._thread.start()
        self._busy_indicator.open()

    def _stop_worker_thread(self) -> None:
        # The worker has already emitted its last signal, but the thread may still be
        # running, and deleting it at that moment would crash the app
        self._worker.deleteLater()
        self._thread.quit()
        self._thread.wait()
        self._thread.deleteLater()
        self._is_operation_running = False

    def _update_load_progress(self, progress: int) -> None:
        self._busy_indicator.set_value(progress)
        QApplication.processEvents()

    def _file_load_completed(self) -> None:
        self._busy_indicator.set_progress_bar_range(0, 0)
        self._busy_indicator.set_lower_text("Updating User Interface...")
        self._view.set_item_view_update_state(enabled=True)
        QApplication.processEvents()

        if not isinstance(self._worker, LoadFileWorker):
            raise TypeError("Worker must be an instance of LoadFileWorker.")

        data = self._worker.data
        record_keeper = self._worker.record_keeper
        self._stop_worker_thread()

        path = self._worker.path
        as_template = self._worker.as_template
        self._current_file_path = None if as_template else path
        self._encryption_session = self._worker.encryption_session
        self.event_load_record_keeper(record_keeper)

        self.update_unsaved_changes(unsaved_changes=False)

        if not as_template:
            self._add_recent_path(path)

        logging.info(
            f"File loaded: {path}, {as_template=}, version={data['version']}, "
            f"datetime_saved={data['datetime_saved']}, "
            f"Currencies: {len(record_keeper.currencies)}, "
            f"Exchange Rates: {len(record_keeper.exchange_rates)}, "
            f"Securities: {len(record_keeper.securities)}, "
            f"AccountGroups: {len(record_keeper.account_groups)}, "
            f"Accounts: {len(record_keeper.accounts)}, "
            f"Transactions: {len(record_keeper.transactions)}, "
            f"Categories: {len(record_keeper.categories)}, "
            f"Tags: {len(record_keeper.tags)}, "
            f"Payees: {len(record_keeper.payees)}"
        )
        self._busy_indicator.close()
        self._back_up_file(path)

    def _worker_operation_failed(self) -> None:
        self._view.set_item_view_update_state(enabled=True)
        worker = self._worker
        exception = worker.exception
        path = worker.path
        self._stop_worker_thread()
        self._busy_indicator.close()
        if isinstance(worker, LoadFileWorker) and isinstance(exception, InvalidTag):
            display_error_message(
                "Decryption failed, please check password and try again."
            )
            encryption_session = self._get_encryption_session(path, FileOperation.LOAD)
            if encryption_session is not None:
                self._open_file(
                    path, encryption_session, as_template=worker.as_template
                )
        else:
            handle_exception(exception)

    def _save_to_file(
        self,
        record_keeper: RecordKeeper,
        path: Path,
        encryption_session: EncryptionSession,
        callback: Callable | None = None,
    ) -> None:
        self._busy_indicator = create_multi_step_busy_indicator(
            self._view,
            "Saving data, please wait...",
            100,
            "Starting separate thread...",
        )

        self._thread = QThread()
        self._worker = SaveFileWorker()
        self._worker.moveToThread(self._thread)
        self._worker.path = path
        self._worker.encryption_session = encryption_session
        self._worker.record_keeper = record_keeper
        self._thread.started.connect(self._worker.run)
        self._worker.finished.connect(lambda: self._file_save_completed(callback))
        self._worker.failed.connect(self._worker_operation_failed)
        self._worker.progress.connect(self._update_file_save_progress)
        self._worker.status_text.connect(self._update_file_save_status_text)
        self._worker.progress_unknown.connect(self._update_file_save_progress_bar_range)
        self._view.set_item_view_update_state(enabled=False)
        self._is_operation_running = True
        self._thread.start()
        self._busy_indicator.open()

    def _update_file_save_progress(self, progress: int) -> None:
        self._busy_indicator.set_value(progress)
        QApplication.processEvents()

    def _update_file_save_status_text(self, text: str) -> None:
        self._busy_indicator.set_lower_text(text)
        QApplication.processEvents()

    def _update_file_save_progress_bar_range(self) -> None:
        self._busy_indicator.set_progress_bar_range(0, 0)
        QApplication.processEvents()

    def _file_save_completed(self, callback: Callable | None = None) -> None:
        self._busy_indicator.close()
        self._view.set_item_view_update_state(enabled=True)

        self._stop_worker_thread()

        self._current_file_path = self._worker.path
        self._encryption_session = self._worker.encryption_session
        self.update_unsaved_changes(unsaved_changes=False)

        logging.info(f"File saved: {self._current_file_path}")
        self._add_recent_path(self._current_file_path)
        self._back_up_file(self._current_file_path)

        if callback is not None:
            callback()

    def _back_up_file(self, path: Path) -> None:
        errors = backup_json_file(path)
        if errors:
            directories = "\n".join(
                f"{directory} ({error.strerror or error})"
                for directory, error in errors.items()
            )
            display_error_message(
                f"The file could not be backed up to:\n{directories}\n\n"
                "Check the backup directories in Settings.",
                title="Warning",
            )

    def _initialize_recent_paths(self) -> None:
        self._recent_paths: list[Path] = []
        if not constants.recent_files_path.exists():
            logging.debug("Recent Files not found, initializing to empty list")
        else:
            logging.debug(f"Loading Recent Files: {constants.recent_files_path}")
            try:
                with constants.recent_files_path.open(encoding="UTF-8") as file:
                    paths_as_str: list[str] = json.load(file)
                self._recent_paths = [Path(path) for path in paths_as_str]
            except OSError, TypeError, ValueError:
                logging.exception(
                    "Recent Files are damaged, initializing to empty list"
                )

        self._update_recent_paths_menu()

    def _save_recent_paths(self) -> None:
        paths_as_str = [str(path) for path in self._recent_paths]
        logging.debug(f"Saving Recent Files: {constants.recent_files_path}")
        text = json.dumps(paths_as_str, cls=CustomJSONEncoder)
        write_atomically(constants.recent_files_path, text.encode("UTF-8"))

    def _add_recent_path(self, path: Path) -> None:
        logging.debug(f"Adding a Recent File: {path}")
        if path in self._recent_paths:
            self._recent_paths.remove(path)
        self._recent_paths.insert(0, path)
        del self._recent_paths[MAX_RECENT_FILES:]
        self._recent_paths_changed()

    def _remove_recent_path(self, path: Path) -> None:
        if path in self._recent_paths:
            logging.debug(f"Removing a Recent File: {path}")
            self._recent_paths.remove(path)
            self._recent_paths_changed()

    def _recent_paths_changed(self) -> None:
        try:
            self._save_recent_paths()
        except OSError:  # not worth interrupting a load or save
            logging.exception("Recent Files could not be saved")
        self._update_recent_paths_menu()

    def _update_recent_paths_menu(self) -> None:
        recent_paths = [str(path) for path in self._recent_paths]
        self._view.set_recent_files_menu(recent_paths)

    def clear_recent_paths(self) -> None:
        logging.debug("Clearing Recent Files")
        self._recent_paths = []
        self._save_recent_paths()
        self._update_recent_paths_menu()

    def _get_encryption_session(
        self, path: Path, operation: FileOperation
    ) -> EncryptionSession | None:
        """Returns the session needed to load or save the file, or None if the user
        cancels the password dialog. The current session must be replaced only after
        the operation succeeds, together with the current file path."""

        if path.suffix != ".enc":
            return EncryptionSession()

        if (
            operation == FileOperation.SAVE
            and path == self._current_file_path
            and self._encryption_session.is_password_set
        ):
            return self._encryption_session

        password = self._ask_for_password(operation)
        if password is None:
            return None
        encryption_session = EncryptionSession()
        encryption_session.password = password
        return encryption_session

    def _ask_for_password(self, operation: FileOperation) -> str | None:
        self._dialog = PasswordDialog(self._view)
        if operation == FileOperation.LOAD:
            self._dialog.set_window_title("Decrypt File")
        else:
            self._dialog.set_window_title("Encrypt File")

        self._dialog.signal_ok.connect(self._validate_password_dialog)
        self._dialog.signal_cancel.connect(self._dialog.close)

        logging.debug("Asking the user for password")
        if self._dialog.exec() == PasswordDialog.DialogCode.Accepted:
            logging.debug("Password accepted")
            return self._dialog.password

        logging.debug("Password dialog cancelled")
        return None

    def _validate_password_dialog(self) -> None:
        if len(self._dialog.password) >= constants.PASSWORD_MIN_LENGTH:
            self._dialog.accept()
        else:
            display_error_message(
                f"Password must be at least {constants.PASSWORD_MIN_LENGTH} "
                "characters long."
            )

    def clear_encryption_session(self) -> None:
        if self._encryption_session is None:
            return

        logging.debug("Clearing encryption session")
        self._encryption_session.clear_password_cache()

    def create_demo_template_files(self) -> None:
        """If on Linux, check the share folder to see if
        the Demo and Template files exist"""

        if sys.platform == "win32":
            return

        demo_template_files = (
            constants.demo_basic_file_path,
            constants.demo_mortgage_file_path,
            constants.template_category_en_file_path,
            constants.template_category_cz_file_path,
        )

        for file_path in demo_template_files:
            if not file_path.exists():
                logging.info(f"Creating Demo Template File: {file_path}")
                shutil.copyfile(
                    constants.app_root_path
                    / constants.SAVED_DATA_FOLDER_NAME
                    / file_path.name,
                    file_path,
                )
